from __future__ import annotations

from app.config import get_settings
from app.telegram.http_client import telegram_async_client, telegram_proxy_url


async def register_telegram_webhook() -> None:
    settings = get_settings()
    token = settings.telegram_bot_token.strip()
    if not token:
        print("Telegram webhook: skipped (TELEGRAM_BOT_TOKEN missing)")
        return

    url = settings.telegram_webhook_url
    payload: dict[str, str | bool] = {
        "url": url,
        "drop_pending_updates": True,
    }
    if settings.telegram_webhook_secret:
        payload["secret_token"] = settings.telegram_webhook_secret

    proxy = telegram_proxy_url()
    if proxy:
        print(f"Telegram webhook: using proxy {proxy}", flush=True)
    print(f"Telegram webhook: registering {url} ...", flush=True)
    async with telegram_async_client(timeout=20.0) as client:
        response = await client.post(
            f"https://api.telegram.org/bot{token}/setWebhook",
            json=payload,
        )
        body = response.json()
    if not body.get("ok"):
        raise RuntimeError(f"Telegram setWebhook failed: {body}")
    print("Telegram webhook registered:", url, flush=True)
