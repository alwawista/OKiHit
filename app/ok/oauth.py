import hashlib
import hmac
from urllib.parse import urlencode

import httpx

from app.config import get_settings


def build_oauth_state(ok_user_id: str) -> str:
    settings = get_settings()
    digest = hmac.new(
        settings.secret_key.encode("utf-8"),
        ok_user_id.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:16]
    return f"{ok_user_id}:{digest}"


def parse_oauth_state(state: str) -> str | None:
    settings = get_settings()
    if ":" not in state:
        return None
    ok_user_id, digest = state.split(":", 1)
    expected = hmac.new(
        settings.secret_key.encode("utf-8"),
        ok_user_id.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:16]
    if not hmac.compare_digest(digest, expected):
        return None
    return ok_user_id


def build_ok_oauth_url(ok_user_id: str) -> str:
    settings = get_settings()
    redirect_uri = settings.ok_oauth_callback_url
    params = {
        "client_id": settings.ok_application_id,
        "scope": "VALUABLE_ACCESS;LONG_ACCESS_TOKEN",
        "response_type": "code",
        "redirect_uri": redirect_uri,
        "state": build_oauth_state(ok_user_id),
        "layout": "w",
    }
    return f"https://connect.ok.ru/oauth/authorize?{urlencode(params)}"


async def exchange_oauth_code(code: str) -> dict:
    settings = get_settings()
    payload = {
        "code": code,
        "client_id": settings.ok_application_id,
        "client_secret": settings.ok_application_secret_key,
        "redirect_uri": settings.ok_oauth_callback_url,
        "grant_type": "authorization_code",
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post("https://api.ok.ru/oauth/token.do", data=payload)
        response.raise_for_status()
        body = response.json()
    if "access_token" not in body:
        raise RuntimeError(f"OK OAuth token exchange failed: {body}")
    return body
