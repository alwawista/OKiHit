"""Register Telegram webhook via SOCKS proxy (Tor daemon on 127.0.0.1:9050)."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import get_settings
from app.telegram.http_client import DEFAULT_TOR_SOCKS_PROXY, telegram_async_client, telegram_proxy_url
from app.telegram.registration import register_telegram_webhook


async def check_telegram_api() -> None:
    settings = get_settings()
    token = settings.telegram_bot_token.strip()
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is missing in .env")

    proxy = telegram_proxy_url() or DEFAULT_TOR_SOCKS_PROXY
    print(f"Checking api.telegram.org via {proxy} ...", flush=True)
    async with telegram_async_client(timeout=25.0) as client:
        response = await client.get(f"https://api.telegram.org/bot{token}/getMe")
        body = response.json()
    if not body.get("ok"):
        raise RuntimeError(f"getMe failed: {body}")
    username = body.get("result", {}).get("username", "?")
    print(f"Telegram API OK, bot: @{username}", flush=True)


async def main() -> None:
    proxy = telegram_proxy_url()
    if not proxy:
        print(
            f"TELEGRAM_PROXY_URL is not set, using default Tor proxy: {DEFAULT_TOR_SOCKS_PROXY}",
            flush=True,
        )
        import os

        os.environ["TELEGRAM_PROXY_URL"] = DEFAULT_TOR_SOCKS_PROXY
        get_settings.cache_clear()

    await check_telegram_api()
    await register_telegram_webhook()

    token = get_settings().telegram_bot_token.strip()
    async with telegram_async_client(timeout=20.0) as client:
        response = await client.get(f"https://api.telegram.org/bot{token}/getWebhookInfo")
        print("getWebhookInfo:", response.json(), flush=True)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
