import logging
from typing import Any

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

OK_GRAPH_API = "https://api.ok.ru/graph"


class OkApiClient:
    def __init__(self) -> None:
        self.settings = get_settings()

    def _require_token(self) -> str:
        token = self.settings.ok_access_token
        if not token:
            raise RuntimeError("OK_ACCESS_TOKEN is not configured")
        return token

    @staticmethod
    def format_user_id(ok_user_id: str) -> str:
        if ok_user_id.startswith("user:"):
            return ok_user_id
        return f"user:{ok_user_id}"

    @staticmethod
    def normalize_user_id(raw_user_id: str) -> str:
        if raw_user_id.startswith("user:"):
            return raw_user_id[5:]
        return raw_user_id

    async def send_message_to_user(
        self,
        *,
        ok_user_id: str,
        text: str,
        keyboard: dict | None = None,
    ) -> dict:
        message: dict[str, Any] = {"text": text}
        if keyboard:
            message["attachment"] = {
                "type": "INLINE_KEYBOARD",
                "payload": keyboard,
            }

        body = {
            "recipient": {"user_id": self.format_user_id(ok_user_id)},
            "message": message,
        }
        return await self._post("/me/messages", body)

    async def subscribe_webhook(self, *, url: str | None = None) -> dict:
        webhook_url = url or self.settings.ok_webhook_url
        if not webhook_url:
            raise RuntimeError("OK_WEBHOOK_URL is not configured")
        return await self._post("/me/subscribe", {"url": webhook_url})

    async def _post(self, path: str, payload: dict[str, Any]) -> dict:
        token = self._require_token()
        url = f"{OK_GRAPH_API}{path}"
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                url,
                params={"access_token": token},
                json=payload,
                headers={"Content-Type": "application/json;charset=utf-8"},
            )
            response.raise_for_status()
            body = response.json()
        if isinstance(body, dict) and body.get("error_code"):
            raise RuntimeError(f"OK API error: {body}")
        return body
