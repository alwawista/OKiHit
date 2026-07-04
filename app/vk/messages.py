from app.config import get_settings
from app.db.models import Order
from app.vk.keyboards import inline_keyboard, link_button


def build_vk_listen_url(order: Order) -> str:
    settings = get_settings()
    return order.result_url or f"{settings.app_base_url.rstrip('/')}/song/{order.id}"


def build_vk_mp3_download_url(order: Order) -> str:
    settings = get_settings()
    base = settings.app_base_url.rstrip("/")
    return f"{base}/song/{order.id}/audio.mp3"


def build_vk_song_ready_message(order: Order) -> str:
    title = order.song_title or "Персональная песня"
    return "\n".join(
        [
            "🎉 Готово! Спасибо! 🎂",
            "",
            "Ваша песня называется",
            f"🎶 {title}",
            "",
            "Нажмите кнопку ниже, чтобы послушать песню на сайте.",
            "Там же можно скачать файл и переслать друзьям.",
        ]
    )


def build_vk_song_ready_keyboard(order: Order) -> dict:
    listen_url = build_vk_listen_url(order)
    download_url = build_vk_mp3_download_url(order)
    return inline_keyboard(
        [
            [link_button(text="🎶 Слушать на сайте", url=listen_url)],
            [link_button(text="⬇️ Скачать песню", url=download_url)],
        ]
    )
