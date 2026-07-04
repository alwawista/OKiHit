import logging

from app.db.models import IdentityProvider, Order
from app.ok.adapter import OkNotifier
from app.telegram.adapter import TelegramNotifier
from app.vk.adapter import VkNotifier

logger = logging.getLogger(__name__)


async def send_song_ready(order: Order) -> None:
    if order.source_provider == IdentityProvider.OK.value:
        await OkNotifier().send_song_ready(order)
        return

    if order.source_provider == IdentityProvider.VK.value:
        await VkNotifier().send_song_ready(order)
        return

    if order.source_provider == IdentityProvider.TELEGRAM.value:
        await TelegramNotifier.send_song_ready(order)
        return

    logger.warning(
        "No notifier for provider %s on order %s",
        order.source_provider,
        order.id,
    )


async def send_payment_applied(
    *, provider: str, provider_user_id: str, balance: int
) -> None:
    text = f"Оплата прошла. Доступно хитов: {balance}."
    if provider == IdentityProvider.OK.value:
        await OkNotifier().send_text(provider_user_id, text)
        return

    if provider == IdentityProvider.VK.value:
        await VkNotifier().send_text(provider_user_id, text)
        return

    if provider == IdentityProvider.TELEGRAM.value:
        await TelegramNotifier(provider_user_id).send_text(text)
        return

    logger.warning("No payment notifier for provider %s", provider)
