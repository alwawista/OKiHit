"""Register OK and Telegram webhooks after deploy."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import get_settings
from app.ok.client import OkApiClient
from app.telegram.registration import register_telegram_webhook


async def register_ok_webhook() -> None:
    settings = get_settings()
    if not settings.ok_access_token or not settings.ok_webhook_url:
        print("OK webhook: skipped (OK_ACCESS_TOKEN or OK_WEBHOOK_URL missing)")
        return
    print("OK webhook: registering...", flush=True)
    result = await asyncio.wait_for(OkApiClient().subscribe_webhook(), timeout=20)
    print("OK webhook registered:", result, flush=True)


async def main() -> None:
    print("register_webhooks: start", flush=True)
    # Telegram first — OK API sometimes hangs from VPS.
    await asyncio.wait_for(register_telegram_webhook(), timeout=45)
    await register_ok_webhook()
    print("register_webhooks: done", flush=True)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as exc:
        print(f"Webhook registration error: {exc}", file=sys.stderr)
        sys.exit(1)
