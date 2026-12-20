"""Server-side product event recorder (AUT-400 Phase 0).

Callers add the event in their existing transaction/session. Fields are
deliberately limited to internal identifiers and service metadata — no VIN,
email, tokens, or other PII.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.product_event import ProductEvent


async def record_event(
    db: AsyncSession,
    event_name: str,
    vehicle_id: str | None,
    *,
    service_type: str | None = None,
    source: str | None = None,
    priority: str | None = None,
) -> None:
    db.add(
        ProductEvent(
            event_name=event_name,
            vehicle_id=vehicle_id,
            service_type=service_type,
            source=source,
            priority=priority,
        )
    )
