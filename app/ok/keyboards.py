import json


def link_button(*, text: str, url: str, intent: str = "DEFAULT") -> dict:
    return {
        "type": "LINK",
        "text": text,
        "intent": intent,
        "url": url,
    }


def callback_button(*, text: str, payload: dict, intent: str = "DEFAULT") -> dict:
    return {
        "type": "CALLBACK",
        "text": text,
        "intent": intent,
        "payload": json.dumps(payload, ensure_ascii=False),
    }


def inline_keyboard(rows: list[list[dict]]) -> dict:
    return {"keyboard": {"buttons": rows}}
