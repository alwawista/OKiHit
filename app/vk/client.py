import logging
import random
from typing import Any

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

VK_API_URL = "https://api.vk.com/method"


class VkApiClient:
    def __init__(self) -> None:
        self.settings = get_settings()

    def _require_token(self) -> str:
        token = self.settings.vk_access_token
        if not token:
            raise RuntimeError("VK_ACCESS_TOKEN is not configured")
        return token

    @staticmethod
    def normalize_user_id(raw_user_id: str | int) -> str:
        return str(raw_user_id).strip()

    async def send_message(
        self,
        *,
        vk_user_id: str,
        text: str,
        keyboard: dict | None = None,
    ) -> dict:
        peer_id = int(vk_user_id)
        params: dict[str, Any] = {
            "peer_id": peer_id,
            "message": text,
            "random_id": random.randint(1, 2_147_483_647),
            "access_token": self._require_token(),
            "v": self.settings.vk_api_version,
        }
        if keyboard:
            params["keyboard"] = json_dumps(keyboard)
        return await self._call("messages.send", params)

    async def send_message_event_answer(
        self,
        *,
        event_id: str,
        vk_user_id: str,
        peer_id: int,
        text: str = "",
    ) -> dict:
        params: dict[str, Any] = {
            "event_id": event_id,
            "user_id": int(vk_user_id),
            "peer_id": peer_id,
            "access_token": self._require_token(),
            "v": self.settings.vk_api_version,
        }
        if text:
            params["event_data"] = json_dumps({"type": "show_snackbar", "text": text})
        return await self._call("messages.sendMessageEventAnswer", params)

    async def _call(self, method: str, params: dict[str, Any]) -> dict:
        url = f"{VK_API_URL}/{method}"
        logger.info("VK API request: method=%s", method)
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(url, data=params)
                response.raise_for_status()
                body = response.json()
        except httpx.HTTPError as exc:
            logger.error("VK API transport error: method=%s error=%s", method, exc)
            raise
        if "error" in body:
            logger.error("VK API error: method=%s body=%s", method, body)
            raise RuntimeError(f"VK API error: {body['error']}")
        logger.info("VK API success: method=%s", method)
        return body.get("response", body)


def json_dumps(data: dict) -> str:
    import json

    return json.dumps(data, ensure_ascii=False)
