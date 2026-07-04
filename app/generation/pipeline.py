import time
from decimal import Decimal

from app.config import get_settings
from app.db.models import GenerationJob, Order, OrderStatus
from app.generation.prompts import build_suno_tags
from app.generation.suno import generate_music
from app.generation.yandexgpt import generate_lyrics
from app.moderation.profanity import contains_profanity


async def generate_order_song(session, *, order: Order, job: GenerationJob) -> None:
    settings = get_settings()
    timings: dict[str, float] = {}

    started = time.perf_counter()
    try:
        lyrics_result = await generate_lyrics(order)
    except Exception:
        lyrics_result = await generate_lyrics(order, repair=True)
    timings["yandexgpt_sec"] = round(time.perf_counter() - started, 2)

    if contains_profanity(lyrics_result.lyrics):
        raise ValueError("Generated lyrics failed moderation")

    order.song_title = lyrics_result.song_title
    order.lyrics = lyrics_result.lyrics
    order.minimax_prompt = build_suno_tags(order)
    order.status = OrderStatus.GENERATING_MUSIC.value
    await session.flush()

    started = time.perf_counter()
    mp3_bytes = await generate_music(order, order.lyrics)
    timings["suno_sec"] = round(time.perf_counter() - started, 2)

    path = settings.song_storage_dir / f"{order.id}.mp3"
    path.write_bytes(mp3_bytes)
    order.mp3_path = str(path)
    order.result_url = f"{settings.app_base_url.rstrip('/')}/song/{order.id}"
    job.provider_timings = timings
    job.estimated_cost_rub = Decimal("0.00")
    await session.flush()
