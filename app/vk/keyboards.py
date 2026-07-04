import json
from typing import Any

VK_PAYLOAD_MAX_LEN = 255


def _dump_payload(payload: dict) -> str:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    if len(raw.encode("utf-8")) > VK_PAYLOAD_MAX_LEN:
        raise ValueError(f"VK callback payload too long ({len(raw.encode('utf-8'))} bytes)")
    return raw


def callback_button(*, text: str, payload: dict, color: str = "secondary") -> dict[str, Any]:
    return {
        "action": {
            "type": "callback",
            "label": text,
            "payload": _dump_payload(payload),
        },
        "color": color,
    }


def link_button(*, text: str, url: str) -> dict[str, Any]:
    return {
        "action": {
            "type": "open_link",
            "label": text,
            "link": url,
        },
    }


def inline_keyboard(rows: list[list[dict[str, Any]]]) -> dict[str, Any]:
    return {
        "one_time": False,
        "inline": True,
        "buttons": rows,
    }
