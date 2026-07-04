import re
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Order, OrderStatus

CLAIM_START_PAYLOAD_RE = re.compile(r"^claim_([A-Za-z0-9_-]{16,128})$")
DEFAULT_CLAIM_TTL_DAYS = 30


def parse_claim_start_payload(payload: str) -> str | None:
    match = CLAIM_START_PAYLOAD_RE.match(payload.strip())
    if not match:
        return None
    return match.group(1)


def ensure_telegram_claim_token(
    order: Order,
    *,
    ttl_days: int = DEFAULT_CLAIM_TTL_DAYS,
) -> str:
    if not order.telegram_claim_token:
        order.telegram_claim_token = secrets.token_urlsafe(24)
    if not order.telegram_claim_expires_at:
        order.telegram_claim_expires_at = datetime.now(timezone.utc) + timedelta(days=ttl_days)
    return order.telegram_claim_token


async def get_ready_order_by_claim_token(
    session: AsyncSession,
    *,
    claim_token: str,
) -> Order | None:
    result = await session.execute(
        select(Order)
        .where(
            Order.telegram_claim_token == claim_token,
            Order.status == OrderStatus.DONE.value,
            Order.mp3_path.is_not(None),
        )
        .limit(1)
    )
    return result.scalar_one_or_none()


def is_claim_expired(order: Order) -> bool:
    expires_at = getattr(order, "telegram_claim_expires_at", None)
    if expires_at is None:
        return False
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    return expires_at <= datetime.now(timezone.utc)


async def claim_order_for_telegram(session: AsyncSession, *, order: Order) -> bool:
    """Mark order as claimed. Returns False if already claimed."""
    if order.telegram_claimed_at is not None:
        return False
    order.telegram_claimed_at = datetime.now(timezone.utc)
    await session.flush()
    return True
