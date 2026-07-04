from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.ledger import create_ledger_entry
from app.core.orders import mark_order_paid_and_enqueue
from app.core.referrals import create_money_reward_for_paid_referral
from app.db.models import LedgerEntryType, Order, Payment, PaymentStatus, User
from app.payments.packs import PACKS


async def apply_successful_payment(
    session: AsyncSession,
    *,
    provider: str,
    operation_id: str,
    user: User,
    pack_id: str,
    amount_rub: Decimal,
    label: str,
    raw_payload: dict,
    order_id: UUID | None = None,
) -> tuple[Payment, bool]:
    result = await session.execute(
        select(Payment).where(
            Payment.provider == provider,
            Payment.operation_id == operation_id,
        )
    )
    existing = result.scalar_one_or_none()
    if existing:
        return existing, False

    if pack_id not in PACKS:
        raise ValueError(f"Unknown pack_id: {pack_id}")

    payment = Payment(
        provider=provider,
        operation_id=operation_id,
        user_id=user.id,
        order_id=order_id,
        pack_id=pack_id,
        amount_rub=amount_rub,
        label=label,
        status=PaymentStatus.APPLIED.value,
        raw_payload=raw_payload,
    )
    session.add(payment)
    await session.flush()

    pack = PACKS[pack_id]
    await create_ledger_entry(
        session,
        user=user,
        entry_type=LedgerEntryType.HIT_CREDIT.value,
        amount_hits=pack.hits,
        payment_id=payment.id,
        idempotency_key=f"payment-hit-credit:{provider}:{operation_id}",
        metadata_json={"pack_id": pack_id},
    )

    if order_id:
        order = await session.get(Order, order_id)
        if order:
            await mark_order_paid_and_enqueue(session, order=order, user=user)

    await create_money_reward_for_paid_referral(session, referral_user_id=user.id)
    await audit(
        session,
        event_type="payment.applied",
        entity_type="payment",
        entity_id=str(payment.id),
        payload={"provider": provider, "operation_id": operation_id},
    )
    return payment, True
