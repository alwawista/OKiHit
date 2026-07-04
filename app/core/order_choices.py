GENRES = [
    ("tsoy", "🎸 В стиле Цоя"),
    ("kish", "🧛 Король и Шут"),
    ("asti", "💃 Анна Асти"),
    ("instasamka", "💎 Инстасамка"),
    ("chanson", "🥂 Душевный шансон"),
    ("ruki", "🕺 Руки Вверх"),
    ("disney", "✨ Disney"),
    ("soyuzmult", "🎺 Союзмультфильм"),
    ("lullaby", "👶 Колыбельная"),
    ("custom", "🎹 Свой стиль (опишу в сообщении)"),
]

OCCASIONS = [
    ("birthday", "День рождения"),
    ("personal", "Личное"),
    ("roast", "Прожарка"),
    ("kids", "Детям"),
    ("work", "Работа"),
]

VOICES = [
    ("male", "Мужской"),
    ("female", "Женский"),
    ("any", "Не важно"),
]

_VOICE_LABELS = dict(VOICES)
_GENRE_LABELS = dict(GENRES)
_OCCASION_LABELS = dict(OCCASIONS)


def occasion_label(value: str | None) -> str:
    if not value:
        return "—"
    return _OCCASION_LABELS.get(value, value)


def voice_label(value: str | None) -> str:
    if not value:
        return "—"
    return _VOICE_LABELS.get(value, value)


def genre_label(value: str | None, *, custom_genre: str | None = None) -> str:
    if value == "custom" and custom_genre:
        return custom_genre
    if not value:
        return "—"
    return _GENRE_LABELS.get(value, value)
