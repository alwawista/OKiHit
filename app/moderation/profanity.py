import re

_LEET_TRANSLATION = str.maketrans(
    {
        "0": "о",
        "3": "з",
        "4": "ч",
        "6": "б",
        "x": "х",
        "a": "а",
        "e": "е",
        "o": "о",
        "p": "р",
        "c": "с",
        "y": "у",
    }
)

_PROFANITY_PATTERNS = [
    re.compile(pattern)
    for pattern in (
        r"\bх[уy][йяеёиюли]\w*",
        r"\bп[иеeё]зд\w*",
        r"\bбл[яа]\w*",
        r"\b[еeё]б\w*",
        r"\b[еeё]пт\w*",
        r"\bмуд[ао]\w*",
        r"\bпид[ао]р\w*",
        r"\bсук[аи]\b",
        r"\bгандон\w*",
        r"\bзалуп\w*",
        r"\bшлюх\w*",
    )
]

_INTENT_PATTERNS = [
    re.compile(pattern)
    for pattern in (
        r"мат[её]рн\w*",
        r"с\s+матом",
        r"побольше\s+мата",
        r"нецензурн\w*",
        r"обсценн\w*",
    )
]

_MASKED_PATTERNS = [
    re.compile(pattern)
    for pattern in (
        r"б\s*[*#@!]+\s*[ьяе]",
        r"х\s*[*#@!]+\s*[йяе]",
        r"п\s*[*#@!]+\s*[цз]",
        r"[еe]\s*[*#@!]+\s*[ть]",
    )
]


def contains_profanity(text: str) -> bool:
    normalized = _normalize_text(text)
    compact = re.sub(r"[^а-яa-z0-9]+", "", normalized)
    masked = _normalize_masked_text(text)
    return (
        any(pattern.search(normalized) for pattern in _PROFANITY_PATTERNS)
        or any(pattern.search(compact) for pattern in _PROFANITY_PATTERNS)
        or any(pattern.search(normalized) for pattern in _INTENT_PATTERNS)
        or any(pattern.search(compact) for pattern in _INTENT_PATTERNS)
        or any(pattern.search(masked) for pattern in _MASKED_PATTERNS)
    )


def _normalize_text(text: str) -> str:
    normalized = text.lower().replace("ё", "е").translate(_LEET_TRANSLATION)
    normalized = re.sub(r"[\s._*~`'\"|/\\-]+", " ", normalized)
    return re.sub(r"\s+", " ", normalized).strip()


def _normalize_masked_text(text: str) -> str:
    normalized = text.lower().replace("ё", "е").translate(_LEET_TRANSLATION)
    normalized = re.sub(r"[\s._~`'\"|/\\-]+", " ", normalized)
    return re.sub(r"\s+", " ", normalized).strip()
