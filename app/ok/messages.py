from app.config import get_settings
from app.core.deliveries import ensure_telegram_claim_token
from app.db.models import Order
from app.ok.keyboards import inline_keyboard, link_button


def build_order_telegram_start_payload(order: Order) -> str:
    claim_token = ensure_telegram_claim_token(order)
    return f"claim_{claim_token}"


def build_telegram_claim_link(order: Order) -> str:
    settings = get_settings()
    payload = build_order_telegram_start_payload(order)
    return settings.build_telegram_deep_link(payload)


def build_ok_listen_url(order: Order) -> str:
    settings = get_settings()
    return order.result_url or f"{settings.app_base_url.rstrip('/')}/song/{order.id}"


def build_ok_song_ready_message(order: Order) -> str:
    title = order.song_title or "Персональный хит"
    return "\n".join(
        [
            "🎉 Готово! Спасибо! 🎂",
            "",
            f"🎶 {title}",
            "",
            "Нажмите кнопку ниже, чтобы послушать весь хит.",
            "Пересылайте друзьям, удивляйте именинника и собирайте лайки.",
            "",
            "👇 Хотите трек «с собой» — забирайте MP3 по второй кнопке (через Telegram).",
        ]
    )


def build_ok_song_ready_keyboard(order: Order) -> dict:
    listen_url = build_ok_listen_url(order)
    telegram_link = build_telegram_claim_link(order)
    return inline_keyboard(
        [
            [link_button(text="🎶 Слушать всю песню", url=listen_url, intent="POSITIVE")],
            [link_button(text="📲 Забрать MP3 в Telegram", url=telegram_link)],
        ]
    )