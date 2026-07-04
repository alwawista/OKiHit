from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.audit import audit
from app.core.ledger import create_ledger_entry
from app.core.referrals import mark_payout_paid
from app.db.models import (
    GenerationJob,
    JobStatus,
    LedgerEntryType,
    Order,
    OrderStatus,
    Payment,
    PayoutRequest,
    User,
)
from app.db.session import get_session
from app.worker.queue import enqueue_generation_job

router = APIRouter(prefix="/admin", tags=["admin"])


def require_admin(x_admin_token: str = Header(...)) -> None:
    settings = get_settings()
    if x_admin_token != settings.admin_token:
        raise HTTPException(status_code=403, detail="Forbidden")


@router.get("/payments", dependencies=[Depends(require_admin)])
async def list_payments(session: AsyncSession = Depends(get_session), limit: int = 50):
    result = await session.execute(
        select(Payment).order_by(desc(Payment.created_at)).limit(limit)
    )
    payments = result.scalars().all()
    return [
        {
            "id": str(p.id),
            "operation_id": p.operation_id,
            "user_id": str(p.user_id) if p.user_id else None,
            "pack_id": p.pack_id,
            "amount_rub": str(p.amount_rub),
            "status": p.status,
            "created_at": p.created_at.isoformat() if p.created_at else None,
        }
        for p in payments
    ]


@router.get("/jobs/failed", dependencies=[Depends(require_admin)])
async def list_failed_jobs(session: AsyncSession = Depends(get_session), limit: int = 50):
    result = await session.execute(
        select(GenerationJob)
        .where(
            GenerationJob.status.in_(
                [JobStatus.FAILED_RETRYABLE.value, JobStatus.FAILED_FINAL.value]
            )
        )
        .order_by(desc(GenerationJob.updated_at))
        .limit(limit)
    )
    jobs = result.scalars().all()
    return [
        {
            "id": str(j.id),
            "order_id": str(j.order_id),
            "status": j.status,
            "attempts": j.attempts,
            "error_code": j.error_code,
            "error_message": j.error_message,
        }
        for j in jobs
    ]


@router.post("/jobs/{job_id}/retry", dependencies=[Depends(require_admin)])
async def retry_job(job_id: UUID, session: AsyncSession = Depends(get_session)):
    job = await session.get(GenerationJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status == JobStatus.DONE.value:
        raise HTTPException(status_code=400, detail="Job already done")

    job.status = JobStatus.QUEUED.value
    order = await session.get(Order, job.order_id)
    if order:
        order.status = OrderStatus.QUEUED.value
        order.fail_reason = None
    await audit(
        session,
        event_type="admin.job_retry",
        entity_type="generation_job",
        entity_id=str(job.id),
        actor_type="admin",
    )
    await session.commit()
    await enqueue_generation_job(job.id)
    return {"status": "queued", "job_id": str(job.id)}


@router.post("/orders/{order_id}/refund-hit", dependencies=[Depends(require_admin)])
async def refund_hit(order_id: UUID, session: AsyncSession = Depends(get_session)):
    order = await session.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    user = await session.get(User, order.user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    await create_ledger_entry(
        session,
        user=user,
        entry_type=LedgerEntryType.REFUND_HIT.value,
        amount_hits=1,
        order_id=order.id,
        idempotency_key=f"refund-hit:{order.id}",
    )
    order.status = OrderStatus.REFUNDED.value
    await audit(
        session,
        event_type="admin.refund_hit",
        entity_type="order",
        entity_id=str(order.id),
        actor_type="admin",
    )
    await session.commit()
    return {"status": "refunded", "order_id": str(order.id), "hits_balance": user.hits_balance}


@router.get("/payouts", dependencies=[Depends(require_admin)])
async def list_payouts(session: AsyncSession = Depends(get_session), limit: int = 50):
    result = await session.execute(
        select(PayoutRequest).order_by(desc(PayoutRequest.created_at)).limit(limit)
    )
    payouts = result.scalars().all()
    return [
        {
            "id": str(p.id),
            "user_id": str(p.user_id),
            "amount_rub": str(p.amount_rub),
            "status": p.status,
            "admin_comment": p.admin_comment,
            "created_at": p.created_at.isoformat() if p.created_at else None,
        }
        for p in payouts
    ]


@router.post("/payouts/{payout_id}/paid", dependencies=[Depends(require_admin)])
async def approve_payout(
    payout_id: UUID,
    comment: str = "",
    session: AsyncSession = Depends(get_session),
):
    try:
        payout = await mark_payout_paid(
            session,
            payout_id=payout_id,
            admin_comment=comment or None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await session.commit()
    return {"status": payout.status, "payout_id": str(payout.id)}
