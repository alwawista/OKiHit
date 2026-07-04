import logging

from app.config import get_settings
from app.db.models import Order
from app.db.session import get_session_maker
from app.telegram.client import TelegramApiClient

logger = logging.getLogger(__name__)


class TelegramNotifier:
    def __init__(self, chat_id: int | str) -> None:
        self.chat_id = chat_id
        self.client = TelegramApiClient()

    async def send_text(
        self,
        text: str,
        *,
        reply_markup: dict | None = None,
    ) -> None:
        await self.client.send_message(
            chat_id=self.chat_id,
            text=text,
            reply_markup=reply_markup,
        )

    @classmethod
    async def send_song_ready(cls, order: Order) -> None:
        async with get_session_maker()() as session:
            db_order = await session.get(Order, order.id)
            if db_order is None:
                logger.warning("Order %s not found for Telegram delivery", order.id)
                return
            chat_id = db_order.source_provider_user_id
            title = db_order.song_title or "Персональный хит"
            mp3_path = db_order.mp3_path
            settings = get_settings()
            listen_url = db_order.result_url or f"{settings.app_base_url.rstrip('/')}/song/{db_order.id}"
            await session.commit()

        if not mp3_path:
            logger.warning("Order %s has no MP3 for Telegram delivery", order.id)
            return

        client = TelegramApiClient()
        try:
            await client.send_message(
                chat_id=chat_id,
                text=(
                    "🎉 Готово! Ваш хит записан.\n\n"
                    f"🎶 {title}\n\n"
                    f"Слушайте онлайн: {listen_url}"
                ),
            )
            await client.send_audio(
                chat_id=chat_id,
                file_path=mp3_path,
                caption="🎵 Сохраняйте, пересылайте, ставьте на звонок!",
                title=title,
            )
        except Exception as exc:
            logger.exception("Failed to send song ready to Telegram user %s: %s", chat_id, exc)
            raise
