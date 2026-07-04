import logging

from app.db.models import Order
from app.db.session import get_session_maker
from app.vk.client import VkApiClient
from app.vk.messages import build_vk_song_ready_keyboard, build_vk_song_ready_message

logger = logging.getLogger(__name__)


def _preview_text(text: str, *, limit: int = 80) -> str:
    collapsed = " ".join(text.split())
    if len(collapsed) <= limit:
        return collapsed
    return f"{collapsed[:limit]}…"


class VkNotifier:
    def __init__(self) -> None:
        self.client = VkApiClient()

    async def send_song_ready(self, order: Order) -> None:
        async with get_session_maker()() as session:
            db_order = await session.get(Order, order.id)
            if db_order is None:
                logger.warning("Order %s not found for VK delivery", order.id)
                return
            vk_user_id = db_order.source_provider_user_id
            text = build_vk_song_ready_message(db_order)
            keyboard = build_vk_song_ready_keyboard(db_order)
            await session.commit()
        try:
            await self.client.send_message(
                vk_user_id=vk_user_id,
                text=text,
                keyboard=keyboard,
            )
            logger.info(
                "VK send_song_ready: user=%s text=%r keyboard=%s",
                vk_user_id,
                _preview_text(text),
                bool(keyboard),
            )
        except Exception as exc:
            logger.exception("Failed to send song ready to VK user %s: %s", vk_user_id, exc)
            raise

    async def send_text(
        self,
        vk_user_id: str,
        text: str,
        *,
        keyboard: dict | None = None,
    ) -> None:
        logger.info(
            "VK send_text: user=%s text=%r keyboard=%s",
            vk_user_id,
            _preview_text(text),
            bool(keyboard),
        )
        try:
            await self.client.send_message(
                vk_user_id=vk_user_id,
                text=text,
                keyboard=keyboard,
            )
        except Exception as exc:
            logger.exception("VK send_text failed: user=%s error=%s", vk_user_id, exc)
            raise
