import logging
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin.routes import router as admin_router
from app.config import get_settings
from app.db.models import Order, OrderStatus
from app.db.session import get_engine, get_session, get_session_maker, init_db
from app.ok.oauth import exchange_oauth_code, parse_oauth_state
from app.ok.oauth_tokens import save_user_oauth_token
from app.ok.webhook import process_ok_callback, verify_ok_webhook
from app.core.users import resolve_ok_user
from app.payments.service import process_yoomoney_notification
from app.payments.yoomoney import build_payment_url, is_yoomoney_configured
from app.telegram.webhook import process_telegram_update
from app.vk.callback import process_vk_callback

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    logger.info("OKiHit web app ready")
    yield


app = FastAPI(title="OKiHit", lifespan=lifespan)
app.include_router(admin_router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
async def ready() -> dict[str, str]:
    try:
        engine = get_engine()
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"database unavailable: {exc}") from exc
    return {"status": "ready"}


@app.get("/go/vk")
async def go_vk() -> RedirectResponse:
    settings = get_settings()
    return RedirectResponse(url=settings.vk_bot_chat_url, status_code=302)


@app.post("/vk/callback")
async def vk_callback(request: Request) -> Response:
    try:
        payload = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="invalid json") from exc
    try:
        result = await process_vk_callback(payload)
    except PermissionError:
        logger.warning("VK callback rejected: invalid secret")
        raise HTTPException(status_code=403, detail="invalid callback secret") from None
    except Exception:
        logger.exception("VK callback processing failed")
        raise
    body = result if result is not None else "ok"
    return Response(content=str(body), media_type="text/plain")


@app.get("/ok/oauth/callback", response_class=HTMLResponse)
async def ok_oauth_callback(
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> str:
    settings = get_settings()
    code = request.query_params.get("code")
    state = request.query_params.get("state", "")
    if not code or not state:
        raise HTTPException(status_code=400, detail="missing oauth params")

    ok_user_id = parse_oauth_state(state)
    if not ok_user_id:
        raise HTTPException(status_code=400, detail="invalid oauth state")

    token_body = await exchange_oauth_code(code)
    await resolve_ok_user(session, ok_user_id=ok_user_id)
    await save_user_oauth_token(
        session,
        ok_user_id=ok_user_id,
        access_token=str(token_body["access_token"]),
        expires_in=token_body.get("expires_in"),
    )
    await session.commit()
    return (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        "<title>Доступ подключён</title></head><body>"
        "<h1>Готово!</h1>"
        "<p>Теперь бот будет вовремя напоминать вам о днях рождения друзей в Одноклассниках — ни один праздник не пройдёт мимо.</p>"
        f"<p><a href='{settings.ok_group_url}'>Вернуться в Одноклассники</a></p>"
        "</body></html>"
    )


@app.post("/ok/callback")
async def ok_callback(request: Request) -> Response:
    secret = request.query_params.get("secret") or request.headers.get("X-Ok-Webhook-Secret")
    if not verify_ok_webhook(secret):
        raise HTTPException(status_code=403, detail="invalid webhook secret")

    payload = await request.json()
    await process_ok_callback(payload)
    return Response(content="ok", media_type="text/plain")


async def _dispatch_telegram_update(payload: dict) -> None:
    update_id = payload.get("update_id")
    try:
        async with get_session_maker()() as session:
            await process_telegram_update(session, payload)
            await session.commit()
    except Exception:
        logger.exception("Telegram update %s failed", update_id)


@app.post("/telegram/webhook")
async def telegram_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
) -> Response:
    settings = get_settings()
    if settings.telegram_webhook_secret:
        secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token")
        if secret != settings.telegram_webhook_secret:
            logger.warning(
                "Telegram webhook rejected: secret mismatch (header %s)",
                "present" if secret else "missing",
            )
            raise HTTPException(status_code=403, detail="invalid webhook secret")

    payload = await request.json()
    background_tasks.add_task(_dispatch_telegram_update, payload)
    return Response(content="ok", media_type="text/plain")


@app.post("/payments/yoomoney/notify")
async def yoomoney_notify(request: Request, session: AsyncSession = Depends(get_session)) -> Response:
    form = await request.form()
    params = {k: str(v) for k, v in form.items()}
    ok = await process_yoomoney_notification(session, params)
    if not ok:
        return Response(status_code=400, content="invalid")
    return Response(status_code=200, content="OK")


@app.get("/pay/{order_id}")
async def pay_order(order_id: UUID, session: AsyncSession = Depends(get_session)) -> RedirectResponse:
    order = await session.get(Order, order_id)
    if not order or order.status != OrderStatus.AWAITING_PAYMENT.value:
        raise HTTPException(status_code=404, detail="Order not found")

    if not is_yoomoney_configured():
        raise HTTPException(status_code=503, detail="payment not configured")

    payment_url = build_payment_url(
        provider=order.source_provider,
        provider_user_id=order.source_provider_user_id,
        pack_id="pack_1",
        order_id=order.id,
    )
    return RedirectResponse(url=payment_url, status_code=302)


@app.get("/payment/success", response_class=HTMLResponse)
async def payment_success() -> str:
    settings = get_settings()
    return (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        "<title>Оплата прошла</title></head><body>"
        "<h1>Оплата прошла</h1>"
        "<p>Песня будет записана автоматически. Мы отправим готовый хит в тот бот, где вы оформили заказ — просто ждите музыкальное уведомление.</p>"
        f"<p><a href='{settings.ok_group_url}'>Вернуться в Одноклассники</a></p>"
        "</body></html>"
    )


@app.get("/song/{order_id}", response_class=HTMLResponse)
async def song_page(order_id: UUID, session: AsyncSession = Depends(get_session)) -> str:
    order = await session.get(Order, order_id)
    if not order or order.status != OrderStatus.DONE.value:
        raise HTTPException(status_code=404, detail="Song not found")

    title = order.song_title or "Персональный хит"
    lyrics = (order.lyrics or "").replace("\n", "<br>")
    mp3_link = f"/song/{order_id}/audio.mp3"
    return (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        f"<title>{title}</title>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        "<style>body{font-family:sans-serif;max-width:720px;margin:2rem auto;padding:0 1rem}"
        "audio{width:100%;margin:1rem 0}.lyrics{line-height:1.6;color:#333}</style>"
        "</head><body>"
        f"<h1>{title}</h1>"
        f"<audio controls src='{mp3_link}'></audio>"
        f"<div class='lyrics'>{lyrics}</div>"
        "</body></html>"
    )


@app.get("/song/{order_id}/audio.mp3")
async def song_audio(order_id: UUID, session: AsyncSession = Depends(get_session)) -> FileResponse:
    order = await session.get(Order, order_id)
    if not order or not order.mp3_path or order.status != OrderStatus.DONE.value:
        raise HTTPException(status_code=404, detail="Audio not found")
    path = Path(order.mp3_path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Audio file missing")
    return FileResponse(path, media_type="audio/mpeg", filename=f"{order_id}.mp3")
