import asyncio
import time

import httpx

from app.config import get_settings
from app.generation.prompts import build_suno_tags

_DONE_STATUSES = {"success"}
_FAILED_STATUSES = {"failed", "error"}
_PENDING_STATUSES = {"processing", "starting", "pending", "queued", "running"}


async def generate_music(order, lyrics: str) -> bytes:
    settings = get_settings()
    if not settings.gen_api_key:
        raise RuntimeError("GenAPI key not configured")

    tags = order.minimax_prompt or build_suno_tags(order)
    title = order.song_title or "OKiHit"
    base = settings.gen_api_base_url.rstrip("/")
    network_id = settings.suno_network_id

    payload = {
        "title": title,
        "tags": tags,
        "prompt": lyrics,
        "model": settings.suno_model,
        "translate_input": False,
    }
    headers = {
        "Authorization": f"Bearer {settings.gen_api_key}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=httpx.Timeout(600.0)) as client:
        response = await client.post(
            f"{base}/networks/{network_id}",
            json=payload,
            headers=headers,
        )
        response.raise_for_status()
        body = response.json()
        request_id = body.get("request_id")
        if request_id is None:
            raise RuntimeError(f"GenAPI Suno returned no request_id: {body}")

        audio_url = await _poll_for_audio_url(
            client,
            base=base,
            request_id=request_id,
            headers=headers,
        )
        audio_response = await client.get(audio_url)
        audio_response.raise_for_status()
        return audio_response.content


async def _poll_for_audio_url(
    client: httpx.AsyncClient,
    *,
    base: str,
    request_id: int | str,
    headers: dict[str, str],
    poll_interval: float = 15.0,
    max_wait: float = 600.0,
) -> str:
    deadline = time.monotonic() + max_wait

    while time.monotonic() < deadline:
        response = await client.get(f"{base}/request/get/{request_id}", headers=headers)
        response.raise_for_status()
        body = response.json()
        status = str(body.get("status") or "").lower()

        if status in _DONE_STATUSES:
            audio_url = extract_audio_url(body)
            if not audio_url:
                raise RuntimeError(f"GenAPI Suno success without audio URL: {body}")
            return audio_url
        if status in _FAILED_STATUSES:
            raise RuntimeError(f"GenAPI Suno generation failed: {body}")
        if status and status not in _PENDING_STATUSES:
            raise RuntimeError(f"GenAPI Suno returned unexpected status {status!r}: {body}")

        await asyncio.sleep(poll_interval)

    raise TimeoutError(f"GenAPI Suno generation timed out for request_id={request_id}")


def extract_audio_url(body: dict) -> str | None:
    result = body.get("result")
    if isinstance(result, list):
        for item in result:
            url = _normalize_audio_url(item)
            if url:
                return url

    full_response = body.get("full_response")
    if isinstance(full_response, list):
        for item in full_response:
            if not isinstance(item, dict):
                continue
            for key in ("audio_url", "url", "audio"):
                url = _normalize_audio_url(item.get(key))
                if url:
                    return url

    return None


def _normalize_audio_url(value) -> str | None:
    if isinstance(value, str) and value.startswith(("http://", "https://")):
        return value
    if isinstance(value, dict):
        for key in ("audio_url", "url", "audio"):
            nested = value.get(key)
            if isinstance(nested, str) and nested.startswith(("http://", "https://")):
                return nested
    return None
