import logging
from typing import Any

from app.core.users import resolve_ok_user
from app.db.session import get_session_maker
from app.ok.client import OkApiClient
from app.ok.handlers import handle_message, parse_callback_payload
from app.ok.proactive import on_incoming_message
from app.ok.session import get_session

logger = logging.getLogger(__name__)


def verify_ok_webhook(request_secret: str | None) -> bool:
    from app.config import get_settings

    settings = get_settings()
    if not settings.ok_webhook_secret:
        return True
    return request_secret == settings.ok_webhook_secret


async def process_ok_callback(payload: dict[str, Any]) -> None:
    webhook_type = (payload.get("webhookType") or payload.get("webhook_type") or "").upper()

    if webhook_type == "MESSAGE_CALLBACK":
        await _handle_message_callback(payload)
        return

    if webhook_type in ("MESSAGE_CREATED", "CHAT_SYSTEM"):
        await _handle_message_created(payload)
        return

    logger.debug("Ignored OK webhook type: %s", webhook_type)


async def _handle_message_created(payload: dict[str, Any]) -> None:
    sender = payload.get("sender") or {}
    raw_user_id = sender.get("user_id")
    if not raw_user_id:
        return

    ok_user_id = OkApiClient.normalize_user_id(str(raw_user_id))
    message = payload.get("message") or {}
    text = (message.get("text") or "").strip()
    payload_data: dict[str, Any] = {}

    async with get_session_maker()() as session:
        await resolve_ok_user(session, ok_user_id=ok_user_id)
        await session.commit()

    session_data = await get_session(ok_user_id)
    if text and not session_data.get("step"):
        await on_incoming_message(ok_user_id=ok_user_id, text=text)

    await handle_message(ok_user_id=ok_user_id, text=text, payload=payload_data)


async def _handle_message_callback(payload: dict[str, Any]) -> None:
    callback = payload.get("callback") or {}
    sender = callback.get("sender") or payload.get("sender") or {}
    raw_user_id = sender.get("user_id")
    if not raw_user_id:
        return

    ok_user_id = OkApiClient.normalize_user_id(str(raw_user_id))
    raw_payload = callback.get("payload") or ""
    payload_data = parse_callback_payload(str(raw_payload))

    async with get_session_maker()() as session:
        await resolve_ok_user(session, ok_user_id=ok_user_id)
        await session.commit()

    await handle_message(ok_user_id=ok_user_id, text="", payload=payload_data)
