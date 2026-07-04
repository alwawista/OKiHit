import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.deliveries import (
    claim_order_for_telegram,
    get_ready_order_by_claim_token,
    is_claim_expired,
    parse_claim_start_payload,
)
from app.core.users import resolve_telegram_user
from app.db.models import IdentityProvider
from app.telegram.client import TelegramApiClient
from app.telegram.handlers import handle_message
from app.telegram.keyboards import decode_callback

logger = logging.getLogger(__name__)

MSG_ALREADY_CLAIMED = (
    "Этот трек уже был выдан. Загляните в историю переписки с ботом — MP3 вас там дождался."
)
MSG_EXPIRED = (
    "Ссылка на MP3 уже устала и устарела 🙂\n"
    "Откройте последнее сообщение бота в Одноклассниках и снова нажмите кнопку «Забрать MP3»."
)
MSG_NOT_READY = (
    "Песня ещё в студии 🙂\n"
    "Подождите немного и снова нажмите кнопку «Забрать MP3» в Одноклассниках."
)
MSG_SUCCESS = (
    "🎵 Вот твоя песня! 🎉 Сохраняй, пересылай, ставь на звонок — пусть именинник звенит хитом."
)


def _extract_message(update: dict[str, Any]) -> dict[str, Any] | None:
    return update.get("message")


def _extract_start_payload(text: str | None) -> str | None:
    if not text:
        return None
    parts = text.strip().split(maxsplit=1)
    if not parts or parts[0] != "/start":
        return None
    if len(parts) < 2:
        return None
    return parts[1]


async def process_telegram_update(session: AsyncSession, update: dict[str, Any]) -> None:
    callback = update.get("callback_query")
    if callback:
        await _handle_callback_query(session, callback)
        return

    message = _extract_message(update)
    if not message:
        return

    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    if chat_id is None:
        return

    from_user = message.get("from") or {}
    telegram_user_id = str(from_user.get("id", ""))
    if not telegram_user_id:
        return

    text = (message.get("text") or "").strip()

    if text.startswith("/start"):
        start_payload = _extract_start_payload(text)
        if start_payload and parse_claim_start_payload(start_payload):
            await _handle_ok_claim_handoff(
                session,
                chat_id=chat_id,
                telegram_user_id=telegram_user_id,
                from_user=from_user,
                claim_payload=start_payload,
            )
            return

        await _resolve_user(session, telegram_user_id=telegram_user_id, from_user=from_user)
        await handle_message(
            telegram_user_id=telegram_user_id,
            chat_id=chat_id,
            text=text,
            payload={"cmd": "start"},
        )
        await session.commit()
        return

    await _resolve_user(session, telegram_user_id=telegram_user_id, from_user=from_user)
    await handle_message(
        telegram_user_id=telegram_user_id,
        chat_id=chat_id,
        text=text,
        payload={},
    )
    await session.commit()


async def _handle_callback_query(session: AsyncSession, callback: dict[str, Any]) -> None:
    from_user = callback.get("from") or {}
    message = callback.get("message") or {}
    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    telegram_user_id = str(from_user.get("id", ""))
    if chat_id is None or not telegram_user_id:
        return

    client = TelegramApiClient()
    callback_id = callback.get("id")
    if callback_id:
        await client.answer_callback_query(callback_query_id=str(callback_id))

    payload = decode_callback(str(callback.get("data") or ""))
    await _resolve_user(session, telegram_user_id=telegram_user_id, from_user=from_user)
    await handle_message(
        telegram_user_id=telegram_user_id,
        chat_id=chat_id,
        text="",
        payload=payload,
    )
    await session.commit()


async def _resolve_user(
    session: AsyncSession,
    *,
    telegram_user_id: str,
    from_user: dict[str, Any],
) -> None:
    display_name = " ".join(
        part
        for part in (
            from_user.get("first_name"),
            from_user.get("last_name"),
        )
        if part
    ).strip() or None
    await resolve_telegram_user(
        session,
        telegram_user_id=telegram_user_id,
        display_name=display_name,
        raw_profile=from_user,
    )


async def _handle_ok_claim_handoff(
    session: AsyncSession,
    *,
    chat_id: int | str,
    telegram_user_id: str,
    from_user: dict[str, Any],
    claim_payload: str,
) -> None:
    """MP3 handoff for orders created in OK (deep-link claim_*)."""
    claim_token = parse_claim_start_payload(claim_payload)
    if not claim_token:
        return

    client = TelegramApiClient()
    order = await get_ready_order_by_claim_token(session, claim_token=claim_token)
    if not order:
        await client.send_message(chat_id=chat_id, text=MSG_NOT_READY)
        return

    if order.source_provider == IdentityProvider.TELEGRAM.value:
        await client.send_message(
            chat_id=chat_id,
            text="Эта песня уже оформлена в Telegram — дождитесь сообщения с MP3 от бота.",
        )
        return

    if is_claim_expired(order):
        await client.send_message(chat_id=chat_id, text=MSG_EXPIRED)
        return

    if order.telegram_claimed_at is not None:
        await client.send_message(chat_id=chat_id, text=MSG_ALREADY_CLAIMED)
        return

    claimed = await claim_order_for_telegram(session, order=order)
    if not claimed:
        await client.send_message(chat_id=chat_id, text=MSG_ALREADY_CLAIMED)
        return

    await _resolve_user(session, telegram_user_id=telegram_user_id, from_user=from_user)

    try:
        title = order.song_title or "Персональный хит"
        await client.send_audio(
            chat_id=chat_id,
            file_path=order.mp3_path or "",
            caption=MSG_SUCCESS,
            title=title,
        )
    except Exception as exc:
        order.telegram_claimed_at = None
        await session.flush()
        logger.exception("Failed to send MP3 to Telegram for order %s: %s", order.id, exc)
        await client.send_message(
            chat_id=chat_id,
            text="Не удалось отправить файл — видимо, сеть решила взять паузу.\n"
            "Попробуйте ещё раз через минуту.",
        )
        return

    await audit(
        session,
        event_type="delivery.telegram_claimed",
        entity_type="order",
        entity_id=str(order.id),
        payload={
            "claim_token": claim_token,
            "ok_user_id": order.source_provider_user_id,
            "telegram_user_id": telegram_user_id,
        },
    )
    await session.commit()
