import logging
from typing import Any

from app.config import get_settings
from app.core.users import resolve_vk_user
from app.db.session import get_session_maker
from app.vk.client import VkApiClient
from app.vk.handlers import handle_message, parse_callback_payload

logger = logging.getLogger(__name__)


def verify_vk_callback(body: dict[str, Any]) -> bool:
    settings = get_settings()
    if not settings.vk_secret_key:
        return True
    secret = body.get("secret")
    return secret == settings.vk_secret_key


async def process_vk_callback(body: dict[str, Any]) -> str | None:
    event_type = str(body.get("type") or "")
    logger.info("VK callback dispatch: type=%s", event_type or "unknown")

    if event_type == "confirmation":
        settings = get_settings()
        if not settings.vk_confirmation_token:
            raise RuntimeError("VK_CONFIRMATION_TOKEN is not configured")
        return settings.vk_confirmation_token

    if not verify_vk_callback(body):
        raise PermissionError("invalid vk callback secret")

    if event_type == "message_new":
        await _handle_message_new(body)
        return "ok"

    if event_type == "message_event":
        await _handle_message_event(body)
        return "ok"

    logger.info("VK callback ignored: type=%s", event_type)
    return "ok"


async def _handle_message_new(body: dict[str, Any]) -> None:
    obj = body.get("object") or {}
    message = obj.get("message") or obj
    from_id = message.get("from_id")
    if not from_id:
        logger.warning("VK message_new without from_id")
        return

    vk_user_id = VkApiClient.normalize_user_id(from_id)
    text = (message.get("text") or "").strip()
    payload_data: dict[str, Any] = {}

    raw_payload = message.get("payload")
    if raw_payload:
        payload_data = parse_callback_payload(raw_payload)

    logger.info("VK message_new: user=%s text=%r", vk_user_id, text[:80] if text else "")

    async with get_session_maker()() as session:
        await resolve_vk_user(session, vk_user_id=vk_user_id)
        await session.commit()

    if not text and not payload_data:
        return

    await handle_message(vk_user_id=vk_user_id, text=text, payload=payload_data)


async def _handle_message_event(body: dict[str, Any]) -> None:
    obj = body.get("object") or {}
    vk_user_id = VkApiClient.normalize_user_id(obj.get("user_id") or "")
    if not vk_user_id:
        logger.warning("VK message_event without user_id")
        return

    payload_data = parse_callback_payload(obj.get("payload"))
    event_id = str(obj.get("event_id") or "")
    peer_id = int(obj.get("peer_id") or vk_user_id)

    logger.info("VK message_event: user=%s payload=%s", vk_user_id, payload_data)

    async with get_session_maker()() as session:
        await resolve_vk_user(session, vk_user_id=vk_user_id)
        await session.commit()

    client = VkApiClient()
    if event_id:
        try:
            await client.send_message_event_answer(
                event_id=event_id,
                vk_user_id=vk_user_id,
                peer_id=peer_id,
            )
        except Exception as exc:
            logger.warning("VK event answer failed: %s", exc)

    if payload_data:
        await handle_message(vk_user_id=vk_user_id, text="", payload=payload_data)


def parse_message_payload(raw: str | None) -> dict:
    return parse_callback_payload(raw)
