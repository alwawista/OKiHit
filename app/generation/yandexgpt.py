import json
import re

import httpx

from app.config import get_settings
from app.generation.prompts import LyricsResult, build_yandex_messages

YANDEX_COMPLETION_URL = (
    "https://llm.api.cloud.yandex.net/foundationModels/v1/completion"
)


def _parse_lyrics_json(text: str) -> LyricsResult:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\n?", "", text)
        text = re.sub(r"\n?```$", "", text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            raise ValueError(f"Cannot parse YandexGPT response: {text[:200]}")
        data = json.loads(match.group())
    return LyricsResult(
        song_title=str(data.get("song_title", "Персональный хит")),
        lyrics=str(data["lyrics"]),
    )


async def generate_lyrics(order, *, repair: bool = False) -> LyricsResult:
    settings = get_settings()
    if not settings.yandex_api_key or not settings.yandex_folder_id:
        raise RuntimeError("YandexGPT credentials not configured")

    messages = build_yandex_messages(order)
    if repair:
        messages.append(
            {
                "role": "user",
                "text": "Предыдущий ответ был невалидным. Верни только валидный JSON с полями song_title и lyrics.",
            }
        )

    payload = {
        "modelUri": f"gpt://{settings.yandex_folder_id}/{settings.yandex_gpt_model}",
        "completionOptions": {
            "stream": False,
            "temperature": 0.6,
            "maxTokens": "1200",
        },
        "messages": messages,
    }
    headers = {
        "Authorization": f"Api-Key {settings.yandex_api_key}",
        "x-folder-id": settings.yandex_folder_id,
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(YANDEX_COMPLETION_URL, json=payload, headers=headers)
        response.raise_for_status()
        body = response.json()

    text = body["result"]["alternatives"][0]["message"]["text"]
    return _parse_lyrics_json(text)
