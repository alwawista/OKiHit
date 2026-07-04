import logging

from app.db.models import Order
from app.db.session import get_session_maker
from app.ok.client import OkApiClient
from app.ok.messages import (
    build_ok_song_ready_keyboard,
    build_ok_song_ready_message,
)

logger = logging.getLogger(__name__)


class OkNotifier:
    def __init__(self) -> None:
        self.client = OkApiClient()

    async def send_song_ready(self, order: Order) -> None:
        async with get_session_maker()() as session:
            db_order = await session.get(Order, order.id)
            if db_order is None:
                logger.warning("Order %s not found for OK delivery", order.id)
                return
            ok_user_id = db_order.source_provider_user_id
            text = build_ok_song_ready_message(db_order)
            keyboard = build_ok_song_ready_keyboard(db_order)
            await session.commit()
        try:
            await self.client.send_message_to_user(
                ok_user_id=ok_user_id,
                text=text,
                keyboard=keyboard,
            )
        except Exception as exc:
            logger.exception("Failed to send song ready to OK user %s: %s", ok_user_id, exc)
            raise

    async def send_text(
        self,
        ok_user_id: str,
        text: str,
        *,
        keyboard: dict | None = None,
    ) -> None:
        await self.client.send_message_to_user(
            ok_user_id=ok_user_id,
            text=text,
            keyboard=keyboard,
        )
