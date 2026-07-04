import json
import time
from typing import Any

from redis.asyncio import Redis

from app.config import get_settings

ACTIVE_USERS_KEY = "ok:active_users"
MESSAGE_LOG_PREFIX = "ok:messages:"
SUGGESTION_SENT_PREFIX = "ok:suggest_sent:"
LAST_HONOREE_PREFIX = "ok:last_honoree:"


async def record_message(*, ok_user_id: str, text: str) -> None:
    redis = Redis.from_url(get_settings().redis_url, decode_responses=True)
    now = int(time.time())
    pipe = redis.pipeline()
    pipe.zadd(ACTIVE_USERS_KEY, {ok_user_id: now})
    entry = json.dumps({"ts": now, "text": text[:500]}, ensure_ascii=False)
    pipe.lpush(f"{MESSAGE_LOG_PREFIX}{ok_user_id}", entry)
    pipe.ltrim(f"{MESSAGE_LOG_PREFIX}{ok_user_id}", 0, 49)
    await pipe.execute()


async def list_active_users(*, within_days: int = 7) -> list[str]:
    redis = Redis.from_url(get_settings().redis_url, decode_responses=True)
    cutoff = int(time.time()) - within_days * 86400
    rows = await redis.zrangebyscore(ACTIVE_USERS_KEY, cutoff, "+inf")
    return list(rows)


async def get_recent_messages(ok_user_id: str, *, limit: int = 10) -> list[dict[str, Any]]:
    redis = Redis.from_url(get_settings().redis_url, decode_responses=True)
    raw_items = await redis.lrange(f"{MESSAGE_LOG_PREFIX}{ok_user_id}", 0, limit - 1)
    result: list[dict[str, Any]] = []
    for raw in raw_items:
        try:
            result.append(json.loads(raw))
        except json.JSONDecodeError:
            continue
    return result


async def was_suggestion_sent(*, ok_user_id: str, dedupe_key: str) -> bool:
    redis = Redis.from_url(get_settings().redis_url, decode_responses=True)
    return bool(await redis.exists(f"{SUGGESTION_SENT_PREFIX}{ok_user_id}:{dedupe_key}"))


async def mark_suggestion_sent(*, ok_user_id: str, dedupe_key: str, ttl_days: int = 14) -> None:
    redis = Redis.from_url(get_settings().redis_url, decode_responses=True)
    await redis.setex(
        f"{SUGGESTION_SENT_PREFIX}{ok_user_id}:{dedupe_key}",
        ttl_days * 86400,
        "1",
    )


async def save_last_honoree(
    *,
    ok_user_id: str,
    honoree_name: str,
    facts: str,
    date_hint: str | None = None,
    ttl_hours: int = 6,
) -> None:
    redis = Redis.from_url(get_settings().redis_url, decode_responses=True)
    payload = {
        "honoree_name": honoree_name,
        "facts": facts[:500],
        "date_hint": date_hint,
        "ts": int(time.time()),
    }
    await redis.setex(
        f"{LAST_HONOREE_PREFIX}{ok_user_id}",
        ttl_hours * 3600,
        json.dumps(payload, ensure_ascii=False),
    )


async def get_last_honoree(ok_user_id: str) -> dict[str, Any] | None:
    redis = Redis.from_url(get_settings().redis_url, decode_responses=True)
    raw = await redis.get(f"{LAST_HONOREE_PREFIX}{ok_user_id}")
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None
