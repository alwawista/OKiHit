import logging
from decimal import Decimal

from app.core.order_choices import GENRES, VOICES
from app.core.orders import create_order, mark_order_paid_and_enqueue
from app.core.users import resolve_telegram_user
from app.db.session import get_session_maker
from app.payments.packs import PACKS
from app.payments.yoomoney import build_payment_url
from app.telegram.adapter import TelegramNotifier
from app.telegram.keyboards import (
    callback_button,
    encode_callback,
    inline_keyboard,
    url_button,
)
from app.telegram.session import clear_session, get_session, save_session
from app.worker.queue import enqueue_generation_job

logger = logging.getLogger(__name__)

BIRTHDAY_OCCASION = "birthday"


async def handle_message(
    *,
    telegram_user_id: str,
    chat_id: int | str,
    text: str,
    payload: dict,
) -> None:
    session_data = await get_session(telegram_user_id)
    cmd = payload.get("cmd") or _map_text_to_cmd(text)
    notifier = TelegramNotifier(chat_id)

    if cmd in ("start", "menu"):
        await clear_and_show_menu(telegram_user_id, chat_id)
        return

    if cmd == "record":
        session_data = {"step": "voice", "occasion": BIRTHDAY_OCCASION}
        prefill = payload.get("prefill_details")
        if prefill:
            session_data["prefill_details"] = str(prefill)
        await save_session(telegram_user_id, session_data)
        await notifier.send_text(
            "Выберите голос для будущего хита:",
            reply_markup=_voice_keyboard(),
        )
        return

    step = session_data.get("step")

    if step == "voice" and payload.get("voice"):
        session_data.update({"step": "genre", "voice_gender": payload["voice"]})
        await save_session(telegram_user_id, session_data)
        await notifier.send_text(
            "Выберите стиль — сейчас решим, кем будет именинник: "
            "рокером, романтиком или героем мультфильма 🙂",
            reply_markup=_genre_keyboard(),
        )
        return

    if step == "genre" and payload.get("genre"):
        genre = payload["genre"]
        if genre == "custom":
            session_data.update({"step": "custom_genre", "genre": genre})
            await save_session(telegram_user_id, session_data)
            await notifier.send_text(
                "Опишите желаемый стиль одним сообщением — "
                "можно смело фантазировать, я всё переведу в музыку.",
            )
            return
        session_data.update({"step": "details", "genre": genre, "custom_genre": None})
        await save_session(telegram_user_id, session_data)
        if await _maybe_confirm_with_prefill(telegram_user_id, chat_id, session_data):
            return
        await notifier.send_text(
            "Напишите одним сообщением: имя именинника и 3–5 фактов о нём "
            "(чем живёт, чем гордится, за что его любите и подшучиваете).",
        )
        return

    if step == "custom_genre" and text:
        session_data.update({"step": "details", "custom_genre": text})
        await save_session(telegram_user_id, session_data)
        if await _maybe_confirm_with_prefill(telegram_user_id, chat_id, session_data):
            return
        await notifier.send_text(
            "Напишите одним сообщением: имя именинника и 3–5 фактов о нём "
            "(чем живёт, чем гордится, за что его любите и подшучиваете).",
        )
        return

    if step == "details" and text:
        session_data.update({"step": "confirm", "order_details": text})
        await save_session(telegram_user_id, session_data)
        await notifier.send_text(
            _build_summary(session_data, text),
            reply_markup=_confirm_keyboard(),
        )
        return

    if step == "confirm" and payload.get("cmd") == "confirm":
        await _confirm_order(telegram_user_id, chat_id, session_data)
        return

    if step == "confirm" and payload.get("cmd") == "restart":
        await clear_and_show_menu(telegram_user_id, chat_id)
        return

    await notifier.send_text(
        "Похоже, я потерял нить разговора 🙂\n"
        "Нажмите «Песня на День рождения» или отправьте /start — начнём всё по порядку.",
        reply_markup=_main_keyboard(),
    )


async def clear_and_show_menu(telegram_user_id: str, chat_id: int | str) -> None:
    await clear_session(telegram_user_id)
    await TelegramNotifier(chat_id).send_text(
        "OKiHit — персональная песня ко Дню рождения 🎂\n"
        "Запишем хит за пару минут: выбирайте стиль, оплачивайте здесь — "
        "и получайте готовый MP3 прямо в этом боте.",
        reply_markup=_main_keyboard(),
    )


async def _maybe_confirm_with_prefill(
    telegram_user_id: str,
    chat_id: int | str,
    session_data: dict,
) -> bool:
    prefill = session_data.get("prefill_details")
    if not prefill:
        return False
    session_data.update({"step": "confirm", "order_details": str(prefill)})
    await save_session(telegram_user_id, session_data)
    await TelegramNotifier(chat_id).send_text(
        _build_summary(session_data, str(prefill)),
        reply_markup=_confirm_keyboard(),
    )
    return True


async def _confirm_order(telegram_user_id: str, chat_id: int | str, session_data: dict) -> None:
    notifier = TelegramNotifier(chat_id)
    async with get_session_maker()() as session:
        user, _ = await resolve_telegram_user(session, telegram_user_id=telegram_user_id)
        order = await create_order(
            session,
            user=user,
            source_provider="telegram",
            source_provider_user_id=telegram_user_id,
            occasion=session_data["occasion"],
            voice_gender=session_data["voice_gender"],
            genre=session_data["genre"],
            custom_genre=session_data.get("custom_genre"),
            order_details=session_data["order_details"],
            price_snapshot_rub=Decimal(str(PACKS["pack_1"].price_rub)),
        )
        if order.moderation_status == "rejected":
            await session.commit()
            await notifier.send_text(
                "Такую песню записать не получится — в тексте есть мат.\n"
                "Давайте переформулируем пожелания без крепких слов, но с тем же настроением.",
            )
            return

        if user.hits_balance >= 1:
            job = await mark_order_paid_and_enqueue(session, order=order, user=user)
            await session.commit()
            await enqueue_generation_job(job.id)
            await clear_session(telegram_user_id)
            await notifier.send_text(
                "Записываю вашу песню — сейчас из фактов родится хит. "
                "Это займёт пару минут, я пришлю MP3 сюда, как только всё будет готово.",
            )
            return

        payment_url = build_payment_url(
            provider="telegram",
            provider_user_id=telegram_user_id,
            pack_id="pack_1",
            order_id=order.id,
        )
        await session.commit()
        await clear_session(telegram_user_id)
        await notifier.send_text(
            "Остался последний шаг — оплата. После неё я автоматически запишу песню "
            "и пришлю MP3 прямо сюда.",
            reply_markup=inline_keyboard(
                [[url_button(text="💳 Оплатить", url=payment_url)]]
            ),
        )


def _build_summary(session_data: dict, facts: str) -> str:
    voice_label = _label_for(VOICES, session_data.get("voice_gender", ""))
    genre_label = _label_for(GENRES, session_data.get("genre", ""))
    custom = session_data.get("custom_genre")
    style = custom or genre_label or session_data.get("genre", "")
    return (
        "Проверьте, всё ли ок с будущей песней:\n\n"
        "Повод: День рождения\n"
        f"Голос: {voice_label}\n"
        f"Стиль: {style}\n"
        f"Факты:\n{facts}\n\n"
        "Если всё верно — жмите «Подтверждаю», пишем хит. "
        "Если что-то не нравится — можно начать заново, я не обижусь 🙂"
    )


def _label_for(choices: list[tuple[str, str]], value: str) -> str:
    for key, label in choices:
        if key == value:
            return label
    return value


def _map_text_to_cmd(text: str) -> str | None:
    lowered = text.lower().strip()
    if lowered in ("/start", "start", "меню", "menu"):
        return "start"
    return None


def _main_keyboard() -> dict:
    return inline_keyboard(
        [[callback_button(text="🎂 Песня на День рождения", callback_data=encode_callback(cmd="record"))]]
    )


def _voice_keyboard() -> dict:
    rows = [
        [callback_button(text=label, callback_data=encode_callback(voice=value))]
        for value, label in VOICES
    ]
    return inline_keyboard(rows)


def _genre_keyboard() -> dict:
    rows = []
    grid = GENRES[:-2]
    for i in range(0, len(grid), 2):
        row = []
        for value, label in grid[i : i + 2]:
            row.append(callback_button(text=label, callback_data=encode_callback(genre=value)))
        rows.append(row)
    for value, label in GENRES[-2:]:
        rows.append([callback_button(text=label, callback_data=encode_callback(genre=value))])
    return inline_keyboard(rows)


def _confirm_keyboard() -> dict:
    return inline_keyboard(
        [
            [callback_button(text="✅ Подтверждаю", callback_data=encode_callback(cmd="confirm"))],
            [callback_button(text="🔄 Начать заново", callback_data=encode_callback(cmd="restart"))],
        ]
    )
