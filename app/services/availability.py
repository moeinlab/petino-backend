from datetime import date, datetime, timedelta
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import BlockedSlot, Reservation, Service, WorkingHour
from app.services.common import now_local_naive
from app.utils.datetime import petino_weekday


async def build_availability(
    db: AsyncSession, service: Service, day: date
) -> list[dict[str, str | bool]]:
    """Generate service slots from working hours and current capacity."""
    weekday = petino_weekday(day)
    result = await db.execute(
        select(WorkingHour).where(
            WorkingHour.center_id == service.center_id,
            WorkingHour.day_of_week == weekday,
        )
    )
    working = result.scalar_one_or_none()
    if working is None or working.is_closed:
        return []

    if service.duration_minutes is None or service.capacity_per_slot is None:
        return []

    now = now_local_naive()
    current = datetime.combine(day, working.open_time)
    closing = datetime.combine(day, working.close_time)
    slots: list[dict[str, str | bool]] = []
    duration = timedelta(minutes=service.duration_minutes)

    while current + duration <= closing:
        end = current + duration
        blocked_result = await db.execute(
            select(BlockedSlot.id)
            .where(
                BlockedSlot.service_id == service.id,
                BlockedSlot.start_time < end,
                BlockedSlot.end_time > current,
            )
            .limit(1)
        )
        reserved_count = int((await db.execute(
            select(func.count(Reservation.id)).where(
                Reservation.service_id == service.id,
                or_(
                    Reservation.status == "confirmed",
                    and_(
                        Reservation.status == "pending_payment",
                        Reservation.hold_expires_at.is_not(None),
                        Reservation.hold_expires_at > now,
                    ),
                ),
                Reservation.slot_start < end,
                Reservation.slot_end > current,
            )
        )).scalar_one())

        slots.append({
            "start_time": current.strftime("%H:%M"),
            "end_time": end.strftime("%H:%M"),
            "is_available": (
                current >= now
                and blocked_result.scalar_one_or_none() is None
                and reserved_count < service.capacity_per_slot
            ),
        })
        current = end
    return slots
