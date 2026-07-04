from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.audit import audit
from app.core.ledger import create_ledger_entry
from app.db.models import (
    LedgerEntryType,
    PayoutMethod,
    PayoutRequest,
    PayoutRequestStatus,
    Referral,
    ReferralReward,
    ReferralRewardStatus,
    ReferralStatus,
    User,
)


async def register_referral(
    session: AsyncSession, *, referrer: User, referral: User
) -> Referral | None:
    if referrer.id == referral.id:
        return None

    result = await session.execute(
        select(Referral).where(Referral.referral_user_id == referral.id)
    )
    existing = result.scalar_one_or_none()
    if existing:
        return existing

    row = Referral(
        referrer_user_id=referrer.id,
        referral_user_id=referral.id,
        status=ReferralStatus.REGISTERED.value,
    )
    session.add(row)
    await session.flush()
    await audit(
        session,
        event_type="referral.registered",
        entity_type="referral",
        entity_id=str(row.id),
    )
    return row


async def create_money_reward_for_paid_referral(
    session: AsyncSession,
    *,
    referral_user_id: UUID,
) -> ReferralReward | None:
    settings = get_settings()
    result = await session.execute(
        select(Referral).where(Referral.referral_user_id == referral_user_id)
    )
    referral = result.scalar_one_or_none()
    if not referral or referral.status != ReferralStatus.REGISTERED.value:
        return None

    monthly_count = await _monthly_reward_count(session, referral.referrer_user_id)
    if monthly_count >= settings.referral_monthly_reward_limit:
        referral.status = ReferralStatus.CANCELLED.value
        await audit(
            session,
            event_type="referral.reward_limit_reached",
            entity_type="referral",
            entity_id=str(referral.id),
        )
        return None

    referral.status = ReferralStatus.REWARDED.value
    referral.paid_at = datetime.utcnow()
    reward = ReferralReward(
        referral_id=referral.id,
        referrer_user_id=referral.referrer_user_id,
        amount_rub=Decimal(str(settings.referral_reward_rub)),
        status=ReferralRewardStatus.HOLD.value,
        hold_until=datetime.utcnow() + timedelta(days=settings.referral_reward_hold_days),
    )
    session.add(reward)
    await session.flush()
    await audit(
        session,
        event_type="referral.reward_hold_created",
        entity_type="referral_reward",
        entity_id=str(reward.id),
    )
    return reward


async def release_due_rewards(session: AsyncSession) -> int:
    result = await session.execute(
        select(ReferralReward).where(
            ReferralReward.status == ReferralRewardStatus.HOLD.value,
            ReferralReward.hold_until <= datetime.utcnow(),
        )
    )
    rewards = list(result.scalars().all())
    released = 0
    for reward in rewards:
        user = await session.get(User, reward.referrer_user_id)
        if not user:
            continue
        reward.status = ReferralRewardStatus.AVAILABLE.value
        await create_ledger_entry(
            session,
            user=user,
            entry_type=LedgerEntryType.REFERRAL_REWARD_AVAILABLE.value,
            amount_rub=reward.amount_rub,
            referral_reward_id=reward.id,
            idempotency_key=f"referral-reward-available:{reward.id}",
        )
        released += 1
    return released


async def create_payout_request(
    session: AsyncSession,
    *,
    user: User,
    amount_rub: Decimal,
    payout_method_id: UUID | None = None,
) -> PayoutRequest:
    settings = get_settings()
    if amount_rub < Decimal(str(settings.referral_min_payout_rub)):
        raise ValueError("Payout amount below minimum")
    if amount_rub > user.money_balance_rub:
        raise ValueError("Insufficient referral money balance")

    payout = PayoutRequest(
        user_id=user.id,
        payout_method_id=payout_method_id,
        amount_rub=amount_rub,
        status=PayoutRequestStatus.REQUESTED.value,
    )
    session.add(payout)
    await audit(session, event_type="payout.requested", entity_type="payout", entity_id=str(payout.id))
    await session.flush()
    return payout


async def mark_payout_paid(session: AsyncSession, *, payout_id: UUID, admin_comment: str | None = None) -> PayoutRequest:
    payout = await session.get(PayoutRequest, payout_id)
    if not payout:
        raise ValueError("Payout not found")
    if payout.status == PayoutRequestStatus.PAID.value:
        return payout
    if payout.status not in (PayoutRequestStatus.REQUESTED.value, PayoutRequestStatus.APPROVED.value):
        raise ValueError(f"Cannot pay payout in status {payout.status}")

    user = await session.get(User, payout.user_id)
    if not user:
        raise ValueError("User not found")
    await create_ledger_entry(
        session,
        user=user,
        entry_type=LedgerEntryType.REFERRAL_REWARD_PAID.value,
        amount_rub=-payout.amount_rub,
        idempotency_key=f"payout-paid:{payout.id}",
        metadata_json={"admin_comment": admin_comment},
    )
    payout.status = PayoutRequestStatus.PAID.value
    payout.admin_comment = admin_comment
    await audit(session, event_type="payout.paid", entity_type="payout", entity_id=str(payout.id))
    return payout


async def upsert_payout_method(
    session: AsyncSession,
    *,
    user: User,
    method_type: str,
    masked_details: str,
    encrypted_details: str | None = None,
) -> PayoutMethod:
    method = PayoutMethod(
        user_id=user.id,
        method_type=method_type,
        masked_details=masked_details,
        encrypted_details=encrypted_details,
    )
    session.add(method)
    await session.flush()
    return method


async def _monthly_reward_count(session: AsyncSession, referrer_user_id: UUID) -> int:
    month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    result = await session.execute(
        select(func.count(ReferralReward.id)).where(
            ReferralReward.referrer_user_id == referrer_user_id,
            ReferralReward.created_at >= month_start,
        )
    )
    return int(result.scalar_one())
