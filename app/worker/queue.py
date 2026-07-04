from uuid import UUID

from arq import create_pool
from arq.connections import RedisSettings

from app.config import get_settings


def redis_settings() -> RedisSettings:
    settings = get_settings()
    return RedisSettings.from_dsn(settings.redis_url)


async def enqueue_generation_job(job_id: UUID) -> None:
    redis = await create_pool(redis_settings())
    await redis.enqueue_job("generate_song_job", str(job_id), _job_id=f"generation:{job_id}")
