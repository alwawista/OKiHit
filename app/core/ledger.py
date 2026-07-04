from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import LedgerEntry, User


async def create_ledger_entry(
    session: AsyncSession,
    *,
    user: User,
    entry_type: str,
    idempotency_key: str,
    amount_hits: int = 0,
    amount_rub: Decimal | int | str = Decimal("0.00"),
    order_id: UUID | None = None,
    payment_id: UUID | None = None,
    referral_reward_id: UUID | None = None,
    metadata_json: dict | None = None,
) -> LedgerEntry | None:
    result = await session.execute(
        select(LedgerEntry).where(LedgerEntry.idempotency_key == idempotency_key)
    )
    existing = result.scalar_one_or_none()
    if existing:
        return None

    amount_rub_decimal = Decimal(str(amount_rub))
    entry = LedgerEntry(
        user_id=user.id,
        entry_type=entry_type,
        amount_hits=amount_hits,
        amount_rub=amount_rub_decimal,
        order_id=order_id,
        payment_id=payment_id,
        referral_reward_id=referral_reward_id,
        idempotency_key=idempotency_key,
        metadata_json=metadata_json,
    )
    user.hits_balance += amount_hits
    user.money_balance_rub += amount_rub_decimal
    session.add(entry)
    await session.flush()
    return entry
