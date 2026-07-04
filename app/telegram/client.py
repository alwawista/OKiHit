import logging
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.telegram.http_client import telegram_async_client

logger = logging.getLogger(__name__)

TELEGRAM_API_BASE = "https://api.telegram.org"


class TelegramApiClient:
    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def _base_url(self) -> str:
        token = self.settings.telegram_bot_token
        if not token:
            raise RuntimeError("TELEGRAM_BOT_TOKEN is not configured")
        return f"{TELEGRAM_API_BASE}/bot{token}"

    async def _call(self, method: str, **params: Any) -> dict:
        async with telegram_async_client(timeout=25.0) as client:
            response = await client.post(f"{self._base_url}/{method}", json=params)
            response.raise_for_status()
            body = response.json()
        if not body.get("ok"):
            raise RuntimeError(f"Telegram API error: {body}")
        return body["result"]

    async def send_message(
        self,
        *,
        chat_id: int | str,
        text: str,
        reply_markup: dict | None = None,
    ) -> dict:
        params: dict[str, Any] = {"chat_id": chat_id, "text": text}
        if reply_markup:
            params["reply_markup"] = reply_markup
        return await self._call("sendMessage", **params)

    async def answer_callback_query(
        self,
        *,
        callback_query_id: str,
        text: str | None = None,
    ) -> dict:
        params: dict[str, Any] = {"callback_query_id": callback_query_id}
        if text:
            params["text"] = text
        return await self._call("answerCallbackQuery", **params)

    async def send_audio(
        self,
        *,
        chat_id: int | str,
        file_path: str,
        caption: str | None = None,
        title: str | None = None,
    ) -> dict:
        path = Path(file_path)
        if not path.is_file():
            raise FileNotFoundError(f"MP3 not found: {file_path}")

        data: dict[str, Any] = {"chat_id": str(chat_id)}
        if caption:
            data["caption"] = caption
        if title:
            data["title"] = title

        async with telegram_async_client(timeout=120.0) as client:
            with path.open("rb") as audio_file:
                response = await client.post(
                    f"{self._base_url}/sendAudio",
                    data=data,
                    files={"audio": (path.name, audio_file, "audio/mpeg")},
                )
            response.raise_for_status()
            body = response.json()
        if not body.get("ok"):
            raise RuntimeError(f"Telegram API error: {body}")
        return body["result"]
