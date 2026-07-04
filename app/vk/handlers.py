import json
import logging
from decimal import Decimal

from app.config import get_settings
from app.core.order_choices import GENRES, VOICES, genre_label, occasion_label, voice_label
from app.core.orders import create_order, mark_order_paid_and_enqueue
from app.core.users import resolve_vk_user
from app.db.session import get_session_maker
from app.ok.lyrics_preview import generate_birthday_lyrics_preview
from app.payments.packs import PACKS
from app.payments.yoomoney import build_short_payment_url, is_yoomoney_configured
from app.vk.adapter import VkNotifier
from app.vk.keyboards import callback_button, inline_keyboard, link_button
from app.vk.session import clear_session, get_session, save_session
from app.worker.queue import enqueue_generation_job

logger = logging.getLogger(__name__)

BIRTHDAY_OCCASION = "birthday"
RUSSIA_DAY_OCCASION = "russia_day"
_TEXT_INPUT_STEPS = frozenset({"details", "custom_genre"})
_MENU_CMD = "start"

_DETAILS_PROMPTS = {
    BIRTHDAY_OCCASION: (
        "Напишите одним сообщением: имя именинника и 3–5 фактов о нём "
        "(чем живёт, чем гордится, за что его любите и подшучиваете)."
    ),
    RUSSIA_DAY_OCCASION: (
        "Напишите одним сообщением: имя человека, которого поздравляем с Днём России, "
        "и 3–5 фактов о нём (чем живёт, чем гордится, за что его уважаете)."
    ),
}

_GENRE_PROMPTS = {
    BIRTHDAY_OCCASION: (
        "Выберите стиль — сейчас решим, кем будет именинник: "
        "рокером, романтиком или героем мультфильма 🙂"
    ),
    RUSSIA_DAY_OCCASION: (
        "Выберите стиль — пусть поздравление с Днём России зазвучит торжественно и по-настоящему 🇷🇺"
    ),
}


def _session_occasion(session_data: dict) -> str:
    return str(session_data.get("occasion") or BIRTHDAY_OCCASION)


def _order_summary(session_data: dict, facts: str) -> str:
    occasion = _session_occasion(session_data)
    return (
        "Проверьте, всё ли в порядке с будущей песней:\n\n"
        f"Повод: {occasion_label(occasion)}\n"
        f"Голос: {voice_label(session_data.get('voice_gender'))}\n"
        f"Стиль: {genre_label(session_data.get('genre'), custom_genre=session_data.get('custom_genre'))}\n"
        f"Факты:\n{facts}\n\n"
        "Если всё верно — жмите «Подтверждаю», пишем песню. "
        "Если что-то не нравится — можно начать заново, я не обижусь 🙂"
    )


def _details_prompt(session_data: dict) -> str:
    return _DETAILS_PROMPTS.get(_session_occasion(session_data), _DETAILS_PROMPTS[BIRTHDAY_OCCASION])


def _genre_prompt(session_data: dict) -> str:
    return _GENRE_PROMPTS.get(_session_occasion(session_data), _GENRE_PROMPTS[BIRTHDAY_OCCASION])


def _preview_text(text: str, *, limit: int = 80) -> str:
    collapsed = " ".join(text.split())
    if len(collapsed) <= limit:
        return collapsed
    return f"{collapsed[:limit]}…"


async def handle_message(*, vk_user_id: str, text: str, payload: dict) -> None:
    if not text and not payload:
        logger.info("VK handle_message: user=%s noop (empty input)", vk_user_id)
        return

    session_data = await get_session(vk_user_id)
    step = session_data.get("step")
    cmd = payload.get("cmd") or _map_text_to_cmd(text, step=step)
    logger.info(
        "VK handle_message: user=%s cmd=%s step=%s text=%r payload_keys=%s",
        vk_user_id,
        cmd,
        step,
        _preview_text(text) if text else "",
        sorted(payload.keys()),
    )
    notifier = VkNotifier()

    if cmd in (_MENU_CMD, "menu"):
        await clear_and_show_menu(vk_user_id)
        return

    if cmd == "connect_friends":
        await notifier.send_text(
            vk_user_id,
            "Напоминания о днях рождения друзей ВК скоро подключим — следите за обновлениями бота.",
        )
        return

    if cmd == "preview_lyrics":
        honoree = str(payload.get("honoree") or "Именинник")
        facts = str(payload.get("facts") or text or "День рождения")
        await notifier.send_text(
            vk_user_id,
            "Секунду, сочиняю черновик текста — превращаю ваши факты в рифмы…",
        )
        try:
            title, lyrics = await generate_birthday_lyrics_preview(
                honoree_name=honoree,
                facts=facts,
            )
        except Exception as exc:
            logger.exception("Lyrics preview failed for %s: %s", vk_user_id, exc)
            await notifier.send_text(
                vk_user_id,
                "Не получилось придумать текст. Такое тоже бывает — давайте попробуем ещё раз чуть позже.",
            )
            return

        preview = lyrics[:1200] + ("…" if len(lyrics) > 1200 else "")
        await notifier.send_text(
            vk_user_id,
            f"📝 Черновик: {title}\n\n{preview}\n\n"
            "Можно уже читать это как готовое поздравление.\n"
            "Если хотите, чтобы эти строки зазвучали с музыкой — закажите полную песню.",
            keyboard=inline_keyboard(
                [
                    [
                        callback_button(
                            text="🎂 Превратить текст в песню",
                            payload={
                                "cmd": "record",
                                "prefill_details": f"{honoree}. {facts[:250]}",
                            },
                            color="positive",
                        )
                    ]
                ]
            ),
        )
        return

    if cmd == "record":
        occasion = str(payload.get("occasion") or BIRTHDAY_OCCASION)
        if occasion == RUSSIA_DAY_OCCASION and not get_settings().is_russia_day_campaign_active:
            await notifier.send_text(
                vk_user_id,
                "Кампания «Песня ко Дню России» уже завершена. "
                "Выберите другой повод в меню или напишите «меню».",
                keyboard=_main_keyboard(),
            )
            return
        session_data = {"step": "voice", "occasion": occasion}
        prefill = payload.get("prefill_details")
        if prefill:
            session_data["prefill_details"] = str(prefill)
        await save_session(vk_user_id, session_data)
        await notifier.send_text(
            vk_user_id,
            "Выберите голос для будущей песни:",
            keyboard=_voice_keyboard(),
        )
        return

    if step == "voice" and payload.get("voice"):
        session_data.update({"step": "genre", "voice_gender": payload["voice"]})
        await save_session(vk_user_id, session_data)
        await notifier.send_text(
            vk_user_id,
            _genre_prompt(session_data),
            keyboard=_genre_keyboard(),
        )
        return

    if step == "genre" and payload.get("genre"):
        genre = payload["genre"]
        if genre == "custom":
            session_data.update({"step": "custom_genre", "genre": genre})
            await save_session(vk_user_id, session_data)
            await notifier.send_text(
                vk_user_id,
                "Опишите желаемый стиль одним сообщением — можно смело фантазировать, я всё переведу в музыку.",
            )
            return
        session_data.update({"step": "details", "genre": genre, "custom_genre": None})
        await save_session(vk_user_id, session_data)
        prefill = session_data.get("prefill_details")
        if prefill:
            session_data.update({"step": "confirm", "order_details": str(prefill)})
            await save_session(vk_user_id, session_data)
            await notifier.send_text(
                vk_user_id, _order_summary(session_data, str(prefill)), keyboard=_confirm_keyboard()
            )
            return
        await notifier.send_text(vk_user_id, _details_prompt(session_data))
        return

    if step == "custom_genre" and text:
        session_data.update({"step": "details", "custom_genre": text})
        await save_session(vk_user_id, session_data)
        prefill = session_data.get("prefill_details")
        if prefill:
            session_data.update({"step": "confirm", "order_details": str(prefill)})
            await save_session(vk_user_id, session_data)
            await notifier.send_text(
                vk_user_id, _order_summary(session_data, str(prefill)), keyboard=_confirm_keyboard()
            )
            return
        await notifier.send_text(vk_user_id, _details_prompt(session_data))
        return

    if step == "details" and text:
        session_data.update({"step": "confirm", "order_details": text})
        await save_session(vk_user_id, session_data)
        await notifier.send_text(
            vk_user_id, _order_summary(session_data, text), keyboard=_confirm_keyboard()
        )
        return

    if step == "confirm" and payload.get("cmd") == "confirm_order":
        await _confirm_order(vk_user_id, session_data)
        return

    if step == "confirm" and payload.get("cmd") == "restart":
        await clear_and_show_menu(vk_user_id)
        return

    logger.info("VK handle_message: user=%s action=show_menu_fallback step=%s", vk_user_id, step)
    await clear_and_show_menu(vk_user_id)


async def clear_and_show_menu(vk_user_id: str) -> None:
    await clear_session(vk_user_id)
    menu_text = (
        "ОКиХит — персональные песни-поздравления за пару минут.\n"
        "Сделайте уникальное аудио-поздравление, послушайте онлайн, скачайте "
        "и отправьте близким одной ссылкой."
    )
    if get_settings().is_russia_day_campaign_active:
        menu_text += (
            "\n\nСейчас в меню — песня ко Дню России:\n\n"
            "выберите получателя\n\n"
            "введите пару деталей (имя, повод, настроение)\n\n"
            "получите готовую песню и поделитесь ею в мессенджерах"
        )
    await VkNotifier().send_text(vk_user_id, menu_text, keyboard=_main_keyboard())


async def _confirm_order(vk_user_id: str, session_data: dict) -> None:
    logger.info("VK confirm_order: user=%s", vk_user_id)
    notifier = VkNotifier()
    async with get_session_maker()() as session:
        user, _ = await resolve_vk_user(session, vk_user_id=vk_user_id)
        order = await create_order(
            session,
            user=user,
            source_provider="vk",
            source_provider_user_id=vk_user_id,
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
                vk_user_id,
                "Такую песню записать не получится — в тексте есть мат.\n"
                "Давайте переформулируем пожелания без крепких слов, но с тем же настроением.",
            )
            return

        if user.hits_balance >= 1:
            job = await mark_order_paid_and_enqueue(session, order=order, user=user)
            await session.commit()
            await enqueue_generation_job(job.id)
            await notifier.send_text(
                vk_user_id,
                "Записываю вашу песню — ваши факты скоро превратятся в музыку. "
                "Это займёт пару минут, я дам знать, когда всё будет готово.",
            )
            return

        if not is_yoomoney_configured():
            await session.commit()
            await notifier.send_text(
                vk_user_id,
                "Оплата пока не настроена на сервере. Напишите администратору — скоро подключим.",
            )
            return

        payment_url = build_short_payment_url(order.id)
        payment_text = (
            "Остался последний шаг — оплата. После неё я автоматически запишу песню "
            "и принесу её вам в бот."
        )
        if get_settings().show_payment_url_in_chat:
            payment_text += f"\n\nСсылка на оплату (можно скопировать):\n{payment_url}"
        await session.commit()
        try:
            await notifier.send_text(
                vk_user_id,
                payment_text,
                keyboard=inline_keyboard(
                    [[link_button(text="💳 Оплатить", url=payment_url)]]
                ),
            )
        except Exception as exc:
            logger.exception("Failed to send payment prompt to VK user %s: %s", vk_user_id, exc)
            await notifier.send_text(
                vk_user_id,
                "Не получилось показать кнопку оплаты. Откройте ссылку вручную:\n"
                f"{payment_url}",
            )


def _map_text_to_cmd(text: str, *, step: str | None) -> str | None:
    if not text or not text.strip():
        return None
    lowered = text.lower().strip()
    if lowered in ("/start", "start", "старт", "начать", "меню", "menu"):
        return _MENU_CMD
    if step in _TEXT_INPUT_STEPS:
        return None
    return _MENU_CMD


def _main_keyboard() -> dict:
    rows: list[list[dict]] = [
        [callback_button(text="🎂 Песня на День рождения", payload={"cmd": "record"})],
    ]
    if get_settings().is_russia_day_campaign_active:
        rows.append(
            [
                callback_button(
                    text="🇷🇺 Песня ко Дню России",
                    payload={"cmd": "record", "occasion": RUSSIA_DAY_OCCASION},
                    color="positive",
                )
            ]
        )
    rows.append(
        [callback_button(text="👥 Дни рождения друзей", payload={"cmd": "connect_friends"})]
    )
    return inline_keyboard(rows)


def _voice_keyboard() -> dict:
    return _choice_keyboard("voice", VOICES)


def _genre_keyboard() -> dict:
    rows = []
    grid = GENRES[:-2]
    for i in range(0, len(grid), 2):
        row = []
        for value, label in grid[i : i + 2]:
            row.append(callback_button(text=label, payload={"genre": value}))
        rows.append(row)
    for value, label in GENRES[-2:]:
        rows.append([callback_button(text=label, payload={"genre": value})])
    return inline_keyboard(rows)


def _choice_keyboard(field: str, choices: list[tuple[str, str]]) -> dict:
    rows = [[callback_button(text=label, payload={field: value})] for value, label in choices]
    return inline_keyboard(rows)


def _confirm_keyboard() -> dict:
    return inline_keyboard(
        [
            [
                callback_button(
                    text="✅ Подтверждаю",
                    payload={"cmd": "confirm_order"},
                    color="positive",
                )
            ],
            [callback_button(text="🔄 Начать заново", payload={"cmd": "restart"})],
        ]
    )


def parse_callback_payload(raw: str | dict | None) -> dict:
    if isinstance(raw, dict):
        return raw
    if raw is None:
        return {}
    raw = str(raw).strip()
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    return {"cmd": raw}
