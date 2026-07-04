from dataclasses import dataclass

OCCASION_LABELS = {
    "birthday": "День рождения / праздник",
    "personal": "Личное",
    "roast": "Угар и прожарка",
    "kids": "Детям",
    "work": "Работа и коллеги",
}

OCCASION_TONE = {
    "birthday": "праздничный, позитивный, с поздравлениями",
    "personal": "нежный, личный, тёплый",
    "roast": "ироничный, с юмором, но без оскорблений",
    "kids": "простые слова, добрый, вдохновляющий",
    "work": "мотивационный, командный, энергичный",
}

GENRE_LABELS = {
    "tsoy": "🎸 В стиле Цоя",
    "kish": "🧛 Король и Шут",
    "asti": "💃 Анна Асти",
    "instasamka": "💎 Инстасамка",
    "chanson": "🥂 Душевный шансон",
    "ruki": "🕺 Руки Вверх",
    "disney": "✨ Disney",
    "soyuzmult": "🎺 Союзмультфильм",
    "lullaby": "👶 Колыбельная",
    "custom": "🎹 Свой вариант",
}

GENRE_TO_SUNO_TAGS = {
    "tsoy": "советский пост-панк, рок 80–90-х, стиль Цоя, энергичный гитарный рок",
    "kish": "хоррор-панк, фолк-панк, театральный стиль Король и Шут",
    "asti": "русский поп, эмоциональный вокал, стиль Анны Асти",
    "instasamka": "pop rap, tiktok style, яркий бит, энергичный вокал",
    "chanson": "русский шансон, душевный, акустическая гитара",
    "ruki": "90s Russian dance pop, Ruki Vverh style, танцевальный поп",
    "disney": "Disney musical, оркестр, вдохновляющая мелодия",
    "soyuzmult": "советский мультфильм, игривый саундтрек, мультяшная атмосфера",
    "lullaby": "колыбельная, мягкая акустика, успокаивающий темп",
}

VOICE_TO_SUNO_TAGS = {
    "male": "мужской вокал",
    "female": "женский вокал",
    "any": "",
}


@dataclass
class LyricsResult:
    song_title: str
    lyrics: str


def genre_label(order) -> str:
    if order.genre == "custom" and order.custom_genre:
        return order.custom_genre
    return GENRE_LABELS.get(order.genre, order.genre)


def build_yandex_messages(order) -> list[dict[str, str]]:
    system = (
        "Ты — автор песен для музыкального бота OKiHit в Одноклассниках. "
        "OKiHit создаёт персональные AI-песни на русском языке: пользователь выбирает повод, "
        "голос, стиль и даёт факты о герое. Ответь ТОЛЬКО валидным JSON без markdown: "
        '{"song_title": "...", "lyrics": "..."}. В поле lyrics используй теги [Verse] и [Chorus]. '
        "Структура песни: [Verse] -> [Chorus] -> [Verse] -> [Chorus]. "
        "Имя героя из фактов должно быть минимум два раза в припеве. "
        "Факты из order_details аккуратно вплетай в куплеты, не выдумывай биографию. "
        "Не используй мат, обсценную лексику, завуалированную нецензурщину, клевету и токсичные "
        "оскорбления. Для roast допустима только мягкая ирония."
    )
    user = (
        f"Повод: {OCCASION_LABELS.get(order.occasion, order.occasion)}. "
        f"Тон: {OCCASION_TONE.get(order.occasion, 'эмоциональный')}. "
        f"Музыкальный стиль: {genre_label(order)}. "
        f"Факты о герое:\n{order.order_details}"
    )
    return [{"role": "system", "text": system}, {"role": "user", "text": user}]


def build_suno_tags(order) -> str:
    if order.genre == "custom" and order.custom_genre:
        base = order.custom_genre
    else:
        base = GENRE_TO_SUNO_TAGS.get(order.genre, "русский поп, современная поп-музыка")
    voice = VOICE_TO_SUNO_TAGS.get(order.voice_gender, "")
    if voice:
        return f"{base}, {voice}"
    return base
