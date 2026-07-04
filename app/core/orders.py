from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.ledger import create_ledger_entry
from app.db.models import (
    GenerationJob,
    JobStatus,
    LedgerEntryType,
    ModerationStatus,
    Order,
    OrderStatus,
    User,
)
from app.moderation.profanity import contains_profanity


async def create_order(
    session: AsyncSession,
    *,
    user: User,
    source_provider: str,
    source_provider_user_id: str,
    occasion: str,
    voice_gender: str,
    genre: str,
    custom_genre: str | None,
    order_details: str,
    price_snapshot_rub: Decimal,
) -> Order:
    if contains_profanity(order_details) or (
        custom_genre and contains_profanity(custom_genre)
    ):
        order = Order(
            user_id=user.id,
            source_provider=source_provider,
            source_provider_user_id=source_provider_user_id,
            occasion=occasion,
            voice_gender=voice_gender,
            genre=genre,
            custom_genre=custom_genre,
            order_details=order_details,
            price_snapshot_rub=price_snapshot_rub,
            status=OrderStatus.FAILED_FINAL.value,
            moderation_status=ModerationStatus.REJECTED.value,
            fail_reason="Input rejected by moderation",
        )
        session.add(order)
        await audit(
            session,
            event_type="moderation.rejected_input",
            entity_type="order",
            entity_id=str(order.id),
        )
        await session.flush()
        return order

    order = Order(
        user_id=user.id,
        source_provider=source_provider,
        source_provider_user_id=source_provider_user_id,
        occasion=occasion,
        voice_gender=voice_gender,
        genre=genre,
        custom_genre=custom_genre,
        order_details=order_details,
        price_snapshot_rub=price_snapshot_rub,
        status=OrderStatus.AWAITING_PAYMENT.value,
        moderation_status=ModerationStatus.PASSED.value,
    )
    session.add(order)
    await session.flush()
    await audit(session, event_type="order.created", entity_type="order", entity_id=str(order.id))
    return order


async def get_order(session: AsyncSession, order_id: UUID) -> Order | None:
    return await session.get(Order, order_id)


async def mark_order_paid_and_enqueue(session: AsyncSession, *, order: Order, user: User) -> GenerationJob:
    if order.status not in (OrderStatus.AWAITING_PAYMENT.value, OrderStatus.PAID.value):
        result = await session.execute(
            select(GenerationJob).where(GenerationJob.order_id == order.id)
        )
        existing = result.scalar_one_or_none()
        if existing:
            return existing

    await create_ledger_entry(
        session,
        user=user,
        entry_type=LedgerEntryType.HIT_DEBIT.value,
        amount_hits=-1,
        order_id=order.id,
        idempotency_key=f"order-hit-debit:{order.id}",
    )
    order.status = OrderStatus.QUEUED.value
    job = GenerationJob(order_id=order.id, status=JobStatus.QUEUED.value)
    session.add(job)
    await session.flush()
    await audit(session, event_type="generation.enqueued", entity_type="order", entity_id=str(order.id))
    return job
