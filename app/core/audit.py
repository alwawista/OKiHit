from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AuditEvent


async def audit(
    session: AsyncSession,
    *,
    event_type: str,
    actor_type: str = "system",
    entity_type: str | None = None,
    entity_id: str | None = None,
    payload: dict | None = None,
) -> AuditEvent:
    event = AuditEvent(
        actor_type=actor_type,
        event_type=event_type,
        entity_type=entity_type,
        entity_id=entity_id,
        payload=payload,
    )
    session.add(event)
    await session.flush()
    return event
