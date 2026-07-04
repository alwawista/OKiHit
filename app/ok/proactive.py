import logging

from app.db.session import get_session_maker
from app.ok.activity import (
    get_last_honoree,
    list_active_users,
    mark_suggestion_sent,
    record_message,
    save_last_honoree,
    was_suggestion_sent,
)
from app.ok.adapter import OkNotifier
from app.ok.birthday_parser import (
    format_birthday_date,
    parse_congratulation_message,
)
from app.ok.keyboards import callback_button, inline_keyboard, link_button
from app.ok.oauth import build_ok_oauth_url
from app.ok.oauth_tokens import get_user_oauth_token
from app.ok.rest_client import OkRestClient

logger = logging.getLogger(__name__)


async def on_incoming_message(*, ok_user_id: str, text: str) -> None:
    if text:
        await record_message(ok_user_id=ok_user_id, text=text)

    signal = parse_congratulation_message(text)
    if not signal:
        return

    honoree_name = signal.honoree_name
    facts = signal.raw_text
    date_hint = signal.date_hint

    if honoree_name:
        await save_last_honoree(
            ok_user_id=ok_user_id,
            honoree_name=honoree_name,
            facts=facts,
            date_hint=date_hint,
        )
    else:
        last_honoree = await get_last_honoree(ok_user_id)
        if last_honoree:
            honoree_name = str(last_honoree.get("honoree_name") or "") or None
            previous_facts = str(last_honoree.get("facts") or "")
            facts = f"{previous_facts}\n{text}".strip()
            date_hint = date_hint or last_honoree.get("date_hint")

    dedupe_subject = (honoree_name or "unknown").lower()
    dedupe_date = date_hint or "no_date"
    dedupe_key = f"msg:{dedupe_subject}:{dedupe_date}"
    if await was_suggestion_sent(ok_user_id=ok_user_id, dedupe_key=dedupe_key):
        return

    await _send_congratulation_suggestion(
        ok_user_id=ok_user_id,
        honoree_name=honoree_name,
        facts=facts,
        dedupe_key=dedupe_key,
        source="message",
    )


async def scan_friend_birthdays_job() -> int:
    sent = 0
    active_users = await list_active_users(within_days=7)
    if not active_users:
        return 0

    rest = OkRestClient()
    notifier = OkNotifier()

    async with get_session_maker()() as session:
        for ok_user_id in active_users:
            token = await get_user_oauth_token(session, ok_user_id=ok_user_id)
            if not token:
                continue

            try:
                birthdays = await rest.get_friends_birthdays(
                    ok_user_id=ok_user_id,
                    user_access_token=token,
                    future=False,
                )
            except Exception as exc:
                logger.warning("friends.getBirthdays failed for %s: %s", ok_user_id, exc)
                continue

            if not birthdays:
                continue

            friend_ids = [str(item["uid"]) for item in birthdays if item.get("uid")]
            try:
                profiles = await rest.get_users_info(user_ids=friend_ids, user_access_token=token)
            except Exception as exc:
                logger.warning("users.getInfo failed for %s: %s", ok_user_id, exc)
                profiles = []

            profile_by_uid = {str(p.get("uid")): p for p in profiles}

            for item in birthdays:
                friend_uid = str(item.get("uid", ""))
                if not friend_uid:
                    continue
                birthday_raw = str(item.get("date", ""))
                dedupe_key = f"friend:{friend_uid}:{birthday_raw}"
                if await was_suggestion_sent(ok_user_id=ok_user_id, dedupe_key=dedupe_key):
                    continue

                profile = profile_by_uid.get(friend_uid, {})
                first = str(profile.get("first_name") or "").strip()
                last = str(profile.get("last_name") or "").strip()
                honoree_name = " ".join(part for part in (first, last) if part).strip() or "друга"
                birthday_label = format_birthday_date(birthday_raw)

                text = (
                    f"🎂 У {honoree_name} скоро день рождения ({birthday_label}).\n"
                    "Запишем для него персональную песню, чтобы обычное «с днём рождения» "
                    "стало главным номером программы?"
                )
                keyboard = _suggestion_keyboard(
                    honoree_name=honoree_name,
                    facts=f"День рождения {birthday_label}. Друг из списка друзей в Одноклассниках.",
                )
                try:
                    await notifier.send_text(ok_user_id, text, keyboard=keyboard)
                    await mark_suggestion_sent(ok_user_id=ok_user_id, dedupe_key=dedupe_key)
                    sent += 1
                except Exception as exc:
                    logger.warning("Failed proactive birthday message to %s: %s", ok_user_id, exc)

    return sent


async def send_connect_friends_prompt(ok_user_id: str) -> None:
    oauth_url = build_ok_oauth_url(ok_user_id)
    text = (
        "Разрешите мне доступ к списку друзей — и я буду вовремя шептать вам про их дни рождения, "
        "чтобы ни один именинник не ушёл без хита."
    )
    keyboard = inline_keyboard(
        [[link_button(text="🔗 Подключить друзей", url=oauth_url, intent="POSITIVE")]]
    )
    await OkNotifier().send_text(ok_user_id, text, keyboard=keyboard)


async def _send_congratulation_suggestion(
    *,
    ok_user_id: str,
    honoree_name: str | None,
    facts: str,
    dedupe_key: str,
    source: str,
) -> None:
    name_label = honoree_name or "именинника"
    text = (
        f"Похоже, вы поздравляете {name_label} 🎉\n"
        "Давайте апгрейдим поздравление до уровня песни: я бесплатно придумаю текст-черновик, "
        "а если зайдёт — запишем полный трек."
    )
    keyboard = _suggestion_keyboard(honoree_name=honoree_name or "Именинник", facts=facts)
    await OkNotifier().send_text(ok_user_id, text, keyboard=keyboard)
    await mark_suggestion_sent(ok_user_id=ok_user_id, dedupe_key=dedupe_key)


def _suggestion_keyboard(*, honoree_name: str, facts: str) -> dict:
    return inline_keyboard(
        [
            [
                callback_button(
                    text="✨ Придумать текст песни",
                    payload={
                        "cmd": "preview_lyrics",
                        "honoree": honoree_name,
                        "facts": facts[:300],
                    },
                    intent="POSITIVE",
                )
            ],
            [
                callback_button(
                    text="🎂 Записать полный трек",
                    payload={
                        "cmd": "record",
                        "prefill_details": f"{honoree_name}. {facts[:250]}",
                    },
                )
            ],
        ]
    )

