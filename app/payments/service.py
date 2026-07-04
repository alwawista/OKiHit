import logging
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.payments import apply_successful_payment
from app.core.users import resolve_platform_user
from app.db.models import GenerationJob
from app.payments.packs import PACKS
from app.payments.yoomoney import parse_amount, parse_label, verify_notification_signature
from app.platforms.notifier import send_payment_applied
from app.worker.queue import enqueue_generation_job

logger = logging.getLogger(__name__)


async def process_yoomoney_notification(
    session: AsyncSession,
    params: dict[str, str],
) -> bool:
    if not verify_notification_signature(params):
        logger.warning("Invalid YuMoney signature")
        return False

    operation_id = params.get("operation_id", "")
    if not operation_id:
        return False

    label = params.get("label", "")
    try:
        provider, provider_user_id, pack_id, order_id = parse_label(label)
    except ValueError:
        logger.warning("Invalid YuMoney label: %s", label)
        return False

    if pack_id not in PACKS:
        logger.warning("Unknown pack_id in label: %s", pack_id)
        return False

    amount = parse_amount(params)
    pack = PACKS[pack_id]
    if amount < pack.price_rub:
        logger.warning("Payment amount %s below pack price %s", amount, pack.price_rub)
        return False

    user, _ = await resolve_platform_user(
        session,
        provider=provider,
        provider_user_id=provider_user_id,
    )
    payment, created = await apply_successful_payment(
        session,
        provider="yoomoney",
        operation_id=operation_id,
        user=user,
        pack_id=pack_id,
        amount_rub=amount,
        label=label,
        raw_payload=params,
        order_id=order_id,
    )
    await session.commit()

    if created and order_id:
        result = await session.execute(
            select(GenerationJob).where(GenerationJob.order_id == order_id)
        )
        job = result.scalar_one_or_none()
        if job:
            await enqueue_generation_job(job.id)

    if created:
        await _notify_payment(
            provider=provider,
            provider_user_id=provider_user_id,
            balance=user.hits_balance,
        )
    return True


async def _notify_payment(*, provider: str, provider_user_id: str, balance: int) -> None:
    try:
        await send_payment_applied(
            provider=provider,
            provider_user_id=provider_user_id,
            balance=balance,
        )
    except Exception as exc:
        logger.warning(
            "Failed to notify %s user %s about payment: %s",
            provider,
            provider_user_id,
            exc,
        )
