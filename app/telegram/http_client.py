from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx

from app.config import get_settings

DEFAULT_TOR_SOCKS_PROXY = "socks5://127.0.0.1:9050"


def telegram_proxy_url() -> str | None:
    value = get_settings().telegram_proxy_url.strip()
    return value or None


def telegram_client_kwargs(*, timeout: float) -> dict[str, Any]:
    kwargs: dict[str, Any] = {"timeout": timeout}
    proxy = telegram_proxy_url()
    if proxy:
        kwargs["proxy"] = proxy
    return kwargs


@asynccontextmanager
async def telegram_async_client(*, timeout: float = 60.0) -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(**telegram_client_kwargs(timeout=timeout)) as client:
        yield client
