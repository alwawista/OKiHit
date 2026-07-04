import hashlib
import logging
from typing import Any

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)


class OkRestClient:
    def __init__(self) -> None:
        self.settings = get_settings()

    @staticmethod
    def _build_sig(params: dict[str, Any], secret_key: str) -> str:
        sign_string = "".join(f"{key}={value}" for key, value in sorted(params.items()))
        sign_string += secret_key
        return hashlib.md5(sign_string.encode("utf-8")).hexdigest()

    def _session_secret(self, access_token: str) -> str:
        raw = f"{access_token}{self.settings.ok_application_secret_key}"
        return hashlib.md5(raw.encode("utf-8")).hexdigest().lower()

    async def call(
        self,
        method: str,
        *,
        params: dict[str, Any] | None = None,
        access_token: str | None = None,
    ) -> Any:
        payload: dict[str, Any] = {
            "method": method,
            "application_key": self.settings.ok_application_key,
            "format": "json",
        }
        if params:
            payload.update(params)
        if access_token:
            payload["access_token"] = access_token
            secret_key = self._session_secret(access_token)
        else:
            secret_key = self.settings.ok_application_secret_key

        payload["sig"] = self._build_sig(payload, secret_key)

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(self.settings.ok_api_base_url, params=payload)
            response.raise_for_status()
            body = response.json()

        if isinstance(body, dict) and body.get("error_code"):
            raise RuntimeError(f"OK REST error: {body}")
        return body

    async def get_friends_birthdays(
        self,
        *,
        ok_user_id: str,
        user_access_token: str,
        future: bool = False,
    ) -> list[dict[str, str]]:
        body = await self.call(
            "friends.getBirthdays",
            params={"uid": ok_user_id, "future": str(future).lower()},
            access_token=user_access_token,
        )
        if not isinstance(body, list):
            return []
        return body

    async def get_users_info(
        self,
        *,
        user_ids: list[str],
        user_access_token: str,
    ) -> list[dict[str, Any]]:
        if not user_ids:
            return []
        body = await self.call(
            "users.getInfo",
            params={
                "uids": ",".join(user_ids),
                "fields": "uid,first_name,last_name,birthday",
            },
            access_token=user_access_token,
        )
        if not isinstance(body, list):
            return []
        return body
