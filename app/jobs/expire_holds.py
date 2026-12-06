import asyncio
import logging
from sqlalchemy import select, update

from app.db.session import SessionLocal
from app.models import Center, DailyCapacity, Reservation
from app.services.common import now_local_naive, notify

logger = logging.getLogger(__name__)


async def expire_holds_once() -> None:
    """Expire unpaid holds and complete reservations whose service has ended."""
    now = now_local_naive()
    async with SessionLocal() as db:
        async with db.begin():
            expired = (await db.execute(
                select(Reservation).where(Reservation.status == "pending_payment",
                    Reservation.hold_expires_at < now).with_for_update()
            )).scalars().all()
            for reservation in expired:
                reservation.status = "expired"
                center = await db.get(Center, reservation.center_id)
                if (center is not None and center.type == "boarding"
                        and reservation.start_date is not None and reservation.end_date is not None):
                    capacities = (await db.execute(select(DailyCapacity).where(
                        DailyCapacity.service_id == reservation.service_id,
                        DailyCapacity.date >= reservation.start_date,
                        DailyCapacity.date < reservation.end_date,
                    ).with_for_update())).scalars().all()
                    for capacity in capacities:
                        capacity.reserved_count = max(0, capacity.reserved_count - 1)
                await notify(db, reservation.user_id, "reservation_update",
                    "رزرو منقضی شد", "فرصت پرداخت تمام شد")

            # Timed services complete at slot_end; boarding completes on checkout date.
            await db.execute(update(Reservation).where(
                Reservation.status == "confirmed", Reservation.slot_end.is_not(None),
                Reservation.slot_end <= now,
            ).values(status="completed"))
            await db.execute(update(Reservation).where(
                Reservation.status == "confirmed", Reservation.end_date.is_not(None),
                Reservation.end_date <= now.date(),
            ).values(status="completed"))


async def expire_holds_loop() -> None:
    """Run reservation state maintenance once per minute."""
    while True:
        try:
            await expire_holds_once()
        except Exception:
            logger.exception("PETINO reservation maintenance failed")
        await asyncio.sleep(60)
