from types import SimpleNamespace

from app.generation.yandexgpt import generate_lyrics


async def generate_birthday_lyrics_preview(
    *,
    honoree_name: str,
    facts: str,
    voice_gender: str = "any",
    genre: str = "chanson",
) -> tuple[str, str]:
    order = SimpleNamespace(
        occasion="birthday",
        voice_gender=voice_gender,
        genre=genre,
        custom_genre=None,
        order_details=(
            f"Имя героя: {honoree_name}. "
            f"Факты и повод для поздравления: {facts}"
        ),
    )
    result = await generate_lyrics(order)
    return result.song_title, result.lyrics
