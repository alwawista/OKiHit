import logging
from datetime import datetime
from uuid import UUID

from app.core.audit import audit
from app.core.referrals import release_due_rewards
from app.db.models import GenerationJob, JobStatus, Order, OrderStatus
from app.db.session import get_session_maker
from app.generation.pipeline import generate_order_song
from app.platforms.notifier import send_song_ready

logger = logging.getLogger(__name__)


async def generate_song_job(ctx, job_id: str) -> None:
    async with get_session_maker()() as session:
        job = await session.get(GenerationJob, UUID(job_id))
        if not job:
            return
        if job.status == JobStatus.DONE.value:
            return

        job.status = JobStatus.RUNNING.value
        job.locked_at = datetime.utcnow()
        job.attempts += 1
        await session.commit()

        try:
            order = await session.get(Order, job.order_id)
            if not order:
                raise RuntimeError("Order not found")
            order.status = OrderStatus.GENERATING_LYRICS.value
            await session.commit()

            await generate_order_song(session, order=order, job=job)

            job.status = JobStatus.DONE.value
            order.status = OrderStatus.DONE.value
            await audit(session, event_type="generation.done", entity_type="order", entity_id=str(order.id))
            await session.commit()
            try:
                await send_song_ready(order)
            except Exception as exc:
                logger.exception("Failed to deliver song for order %s: %s", order.id, exc)
                await audit(
                    session,
                    event_type="delivery.failed",
                    entity_type="order",
                    entity_id=str(order.id),
                    payload={"error": str(exc)},
                )
                await session.commit()
        except Exception as exc:
            if job.attempts < job.max_attempts:
                job.status = JobStatus.FAILED_RETRYABLE.value
                order = await session.get(Order, job.order_id)
                if order:
                    order.status = OrderStatus.FAILED_RETRYABLE.value
                    order.fail_reason = str(exc)
            else:
                job.status = JobStatus.FAILED_FINAL.value
                order = await session.get(Order, job.order_id)
                if order:
                    order.status = OrderStatus.FAILED_FINAL.value
                    order.fail_reason = str(exc)
            job.error_code = exc.__class__.__name__
            job.error_message = str(exc)
            await audit(
                session,
                event_type="generation.failed",
                entity_type="generation_job",
                entity_id=str(job.id),
                payload={"error": str(exc), "attempts": job.attempts},
            )
            await session.commit()
            if job.status == JobStatus.FAILED_RETRYABLE.value:
                raise


async def scan_ok_friend_birthdays_job(ctx) -> int:
    from app.ok.proactive import scan_friend_birthdays_job

    return await scan_friend_birthdays_job()


async def release_referral_rewards_job(ctx) -> int:
    async with get_session_maker()() as session:
        count = await release_due_rewards(session)
        await session.commit()
        return count
