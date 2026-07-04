import json
import logging
from decimal import Decimal

from app.core.order_choices import GENRES, VOICES
from app.core.orders import create_order, mark_order_paid_and_enqueue
from app.core.users import resolve_ok_user
from app.db.session import get_session_maker
from app.ok.adapter import OkNotifier
from app.ok.keyboards import callback_button, inline_keyboard, link_button
from app.ok.session import clear_session, get_session, save_session
from app.payments.packs import PACKS
from app.payments.yoomoney import build_payment_url
from app.ok.lyrics_preview import generate_birthday_lyrics_preview
from app.ok.proactive import send_connect_friends_prompt
from app.worker.queue import enqueue_generation_job

logger = logging.getLogger(__name__)

BIRTHDAY_OCCASION = "birthday"


async def handle_message(*, ok_user_id: str, text: str, payload: dict) -> None:
    session_data = await get_session(ok_user_id)
    cmd = payload.get("cmd") or _map_text_to_cmd(text)
    notifier = OkNotifier()

    if cmd in ("start", "menu"):
        await clear_and_show_menu(ok_user_id)
        return

    if cmd == "connect_friends":
        await send_connect_friends_prompt(ok_user_id)
        return

    if cmd == "preview_lyrics":
        honoree = str(payload.get("honoree") or "Именинник")
        facts = str(payload.get("facts") or text or "День рождения")
        await notifier.send_text(
            ok_user_id,
            "Секунду, сочиняю черновик текста — превращаю ваши факты в рифмы…",
        )
        try:
            title, lyrics = await generate_birthday_lyrics_preview(
                honoree_name=honoree,
                facts=facts,
            )
        except Exception as exc:
            logger.exception("Lyrics preview failed for %s: %s", ok_user_id, exc)
            await notifier.send_text(
                ok_user_id,
                "Не получилось придумать текст. Такое тоже бывает — давайте попробуем ещё раз чуть позже.",
            )
            return

        preview = lyrics[:1200] + ("…" if len(lyrics) > 1200 else "")
        await notifier.send_text(
            ok_user_id,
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
                            intent="POSITIVE",
                        )
                    ]
                ]
            ),
        )
        return

    if cmd == "record":
        session_data = {"step": "voice", "occasion": BIRTHDAY_OCCASION}
        prefill = payload.get("prefill_details")
        if prefill:
            session_data["prefill_details"] = str(prefill)
        await save_session(ok_user_id, session_data)
        await notifier.send_text(
            ok_user_id,
            "Выберите голос для будущего хита:",
            keyboard=_voice_keyboard(),
        )
        return

    step = session_data.get("step")

    if step == "voice" and payload.get("voice"):
        session_data.update({"step": "genre", "voice_gender": payload["voice"]})
        await save_session(ok_user_id, session_data)
        await notifier.send_text(
            ok_user_id,
            "Выберите стиль — сейчас решим, кем будет именинник: рокером, романтиком или героем мультфильма 🙂",
            keyboard=_genre_keyboard(),
        )
        return

    if step == "genre" and payload.get("genre"):
        genre = payload["genre"]
        if genre == "custom":
            session_data.update({"step": "custom_genre", "genre": genre})
            await save_session(ok_user_id, session_data)
            await notifier.send_text(
                ok_user_id,
                "Опишите желаемый стиль одним сообщением — можно смело фантазировать, я всё переведу в музыку.",
            )
            return
        session_data.update({"step": "details", "genre": genre, "custom_genre": None})
        await save_session(ok_user_id, session_data)
        prefill = session_data.get("prefill_details")
        if prefill:
            session_data.update({"step": "confirm", "order_details": str(prefill)})
            await save_session(ok_user_id, session_data)
            summary = (
                "Проверьте, всё ли ок с будущей песней:\n\n"
                "Повод: День рождения\n"
                f"Голос: {session_data.get('voice_gender')}\n"
                f"Стиль: {session_data.get('genre')}\n"
                f"Факты:\n{prefill}\n\n"
                "Если всё верно — жмите «Подтверждаю», пишем хит. "
                "Если что-то не нравится — можно начать заново, я не обижусь 🙂"
            )
            await notifier.send_text(ok_user_id, summary, keyboard=_confirm_keyboard())
            return
        await notifier.send_text(
            ok_user_id,
            "Напишите одним сообщением: имя именинника и 3–5 фактов о нём "
            "(чем живёт, чем гордится, за что его любите и подшучиваете).",
        )
        return

    if step == "custom_genre" and text:
        session_data.update({"step": "details", "custom_genre": text})
        await save_session(ok_user_id, session_data)
        prefill = session_data.get("prefill_details")
        if prefill:
            session_data.update({"step": "confirm", "order_details": str(prefill)})
            await save_session(ok_user_id, session_data)
            summary = (
                "Проверьте, всё ли ок с будущей песней:\n\n"
                "Повод: День рождения\n"
                f"Голос: {session_data.get('voice_gender')}\n"
                f"Стиль: {session_data.get('genre')}\n"
                f"Факты:\n{prefill}\n\n"
                "Если всё верно — жмите «Подтверждаю», пишем хит. "
                "Если что-то не нравится — можно начать заново, я не обижусь 🙂"
            )
            await notifier.send_text(ok_user_id, summary, keyboard=_confirm_keyboard())
            return
        await notifier.send_text(
            ok_user_id,
            "Напишите одним сообщением: имя именинника и 3–5 фактов о нём "
            "(чем живёт, чем гордится, за что его любите и подшучиваете).",
        )
        return

    if step == "details" and text:
        session_data.update({"step": "confirm", "order_details": text})
        await save_session(ok_user_id, session_data)
        summary = (
            "Проверьте, всё ли ок с будущей песней:\n\n"
            "Повод: День рождения\n"
            f"Голос: {session_data.get('voice_gender')}\n"
            f"Стиль: {session_data.get('genre')}\n"
            f"Факты:\n{text}\n\n"
            "Если всё верно — жмите «Подтверждаю», пишем хит. "
            "Если что-то не нравится — можно начать заново, я не обижусь 🙂"
        )
        await notifier.send_text(ok_user_id, summary, keyboard=_confirm_keyboard())
        return

    if step == "confirm" and payload.get("cmd") == "confirm_order":
        await _confirm_order(ok_user_id, session_data)
        return

    if step == "confirm" and payload.get("cmd") == "restart":
        await clear_and_show_menu(ok_user_id)
        return

    await notifier.send_text(
        ok_user_id,
        "Похоже, я потерял нить разговора 🙂\n"
        "Нажмите «Песня на День рождения» или отправьте /start — начнём всё по порядку.",
        keyboard=_main_keyboard(),
    )


async def clear_and_show_menu(ok_user_id: str) -> None:
    await clear_session(ok_user_id)
    await OkNotifier().send_text(
        ok_user_id,
        "OKiHit — персональная песня ко Дню рождения 🎂\n"
        "Запишем хит за пару минут: слушайте в Одноклассниках, "
        "забирайте MP3 в Telegram и удивляйте именинника как рок-звезду.",
        keyboard=_main_keyboard(),
    )


async def _confirm_order(ok_user_id: str, session_data: dict) -> None:
    notifier = OkNotifier()
    async with get_session_maker()() as session:
        user, _ = await resolve_ok_user(session, ok_user_id=ok_user_id)
        order = await create_order(
            session,
            user=user,
            source_provider="ok",
            source_provider_user_id=ok_user_id,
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
                ok_user_id,
                "Такую песню записать не получится — в тексте есть мат.\n"
                "Давайте переформулируем пожелания без крепких слов, но с тем же настроением.",
            )
            return

        if user.hits_balance >= 1:
            job = await mark_order_paid_and_enqueue(session, order=order, user=user)
            await session.commit()
            await enqueue_generation_job(job.id)
            await notifier.send_text(
                ok_user_id,
                "Записываю вашу песню — сейчас из фактов родится хит. "
                "Это займёт пару минут, я дам знать, когда всё будет готово.",
            )
            return

        payment_url = build_payment_url(
            provider="ok",
            provider_user_id=ok_user_id,
            pack_id="pack_1",
            order_id=order.id,
        )
        await session.commit()
        await notifier.send_text(
            ok_user_id,
            "Остался последний шаг — оплата. После неё я автоматически запишу песню "
            "и принесу её вам в бот, как музыкальный курьер.",
            keyboard=inline_keyboard(
                [[link_button(text="💳 Оплатить", url=payment_url, intent="POSITIVE")]]
            ),
        )


def _map_text_to_cmd(text: str) -> str | None:
    lowered = text.lower().strip()
    if lowered in ("/start", "start", "меню", "menu"):
        return "start"
    return None


def _main_keyboard() -> dict:
    return inline_keyboard(
        [
            [callback_button(text="🎂 Песня на День рождения", payload={"cmd": "record"})],
            [callback_button(text="👥 Дни рождения друзей", payload={"cmd": "connect_friends"})],
        ]
    )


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
            [callback_button(text="✅ Подтверждаю", payload={"cmd": "confirm_order"}, intent="POSITIVE")],
            [callback_button(text="🔄 Начать заново", payload={"cmd": "restart"})],
        ]
    )


def parse_callback_payload(raw: str) -> dict:
    raw = raw.strip()
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    return {"cmd": raw}
