def url_button(*, text: str, url: str) -> dict:
    return {"text": text, "url": url}


def callback_button(*, text: str, callback_data: str) -> dict:
    return {"text": text, "callback_data": callback_data}


def inline_keyboard(rows: list[list[dict]]) -> dict:
    return {"inline_keyboard": rows}


def encode_callback(*, cmd: str | None = None, voice: str | None = None, genre: str | None = None) -> str:
    if cmd is not None:
        return f"c:{cmd}"
    if voice is not None:
        return f"v:{voice}"
    if genre is not None:
        return f"g:{genre}"
    return "c:menu"


def decode_callback(data: str) -> dict:
    data = (data or "").strip()
    if data.startswith("c:"):
        return {"cmd": data[2:]}
    if data.startswith("v:"):
        return {"voice": data[2:]}
    if data.startswith("g:"):
        return {"genre": data[2:]}
    return {}
