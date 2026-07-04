import json
from typing import Any

from redis.asyncio import Redis

from app.config import get_settings


async def get_session(telegram_user_id: str) -> dict[str, Any]:
    redis = Redis.from_url(get_settings().redis_url, decode_responses=True)
    raw = await redis.get(_key(telegram_user_id))
    if not raw:
        return {}
    return json.loads(raw)


async def save_session(telegram_user_id: str, data: dict[str, Any]) -> None:
    redis = Redis.from_url(get_settings().redis_url, decode_responses=True)
    await redis.set(_key(telegram_user_id), json.dumps(data, ensure_ascii=False), ex=86400)


async def clear_session(telegram_user_id: str) -> None:
    redis = Redis.from_url(get_settings().redis_url, decode_responses=True)
    await redis.delete(_key(telegram_user_id))


def _key(telegram_user_id: str) -> str:
    return f"tg:session:{telegram_user_id}"
