import re
from dataclasses import dataclass
from datetime import date

CONGRATULATION_MARKERS = (
    "день рождения",
    "днюх",
    "днюшк",
    "с днём рождения",
    "с днем рождения",
    "поздрав",
    "именинник",
    "именины",
    "birthday",
)

HONOREE_PATTERNS = (
    re.compile(
        r"(?:поздрав(?:ляю|ить|им)?|сделать песню|песню|заказать)\s+(?:для\s+)?([А-ЯЁ][а-яё]+)",
        re.IGNORECASE,
    ),
    re.compile(
        r"у\s+([А-ЯЁ][а-яё]+)\s+(?:сегодня|завтра|скоро)?\s*(?:день рождения|днюх)",
        re.IGNORECASE,
    ),
    re.compile(
        r"([А-ЯЁ][а-яё]+),?\s+(?:у тебя|у неё|у него)?\s*(?:сегодня|завтра)?\s*день рождения",
        re.IGNORECASE,
    ),
)

DATE_HINTS = {
    "сегодня": "сегодня",
    "завтра": "завтра",
    "послезавтра": "послезавтра",
    "через неделю": "через неделю",
}


@dataclass(frozen=True)
class CongratulationSignal:
    honoree_name: str | None
    raw_text: str
    confidence: str
    date_hint: str | None = None


def is_congratulation_context(text: str) -> bool:
    lowered = text.lower()
    return any(marker in lowered for marker in CONGRATULATION_MARKERS)


def extract_honoree_name(text: str) -> str | None:
    for pattern in HONOREE_PATTERNS:
        match = pattern.search(text.strip())
        if match:
            name = match.group(1).strip()
            if len(name) >= 2:
                return name
    return None


def extract_date_hint(text: str) -> str | None:
    lowered = text.lower()
    for marker, value in DATE_HINTS.items():
        if marker in lowered:
            return value
    weekday_match = re.search(
        r"\b(в\s+)?(понедельник|вторник|среду|четверг|пятницу|субботу|воскресенье)\b",
        lowered,
    )
    if weekday_match:
        return weekday_match.group(0).strip()
    return None


def parse_congratulation_message(text: str) -> CongratulationSignal | None:
    cleaned = text.strip()
    if len(cleaned) < 8:
        return None
    if not is_congratulation_context(cleaned):
        return None

    honoree = extract_honoree_name(cleaned)
    confidence = "high" if honoree else "medium"
    return CongratulationSignal(
        honoree_name=honoree,
        raw_text=cleaned,
        confidence=confidence,
        date_hint=extract_date_hint(cleaned),
    )


def format_birthday_date(value: str | date) -> str:
    if isinstance(value, date):
        return value.strftime("%d.%m")
    text = str(value).strip()
    if "T" in text:
        text = text.split("T", 1)[0]
    parts = text.split("-")
    if len(parts) == 3:
        return f"{parts[2]}.{parts[1]}"
    return text
