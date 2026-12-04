import asyncio
import logging
from sqlalchemy import update

from app.db.session import SessionLocal
from app.models import Reservation
from app.services.common import now_local_naive, notify

logger = logging.getLogger(__name__)


async def expire_holds_once() -> None:
    """Expire unpaid holds and complete reservations whose service has ended."""
    now = now_local_naive()
    async with SessionLocal() as db:
        async with db.begin():
            result = await db.execute(
                update(Reservation)
                .where(
                    Reservation.status == "pending_payment",
                    Reservation.hold_expires_at < now,
                )
                .values(status="expired")
                .returning(Reservation.id, Reservation.user_id)
            )
            for row in result.all():
                await notify(
                    db,
                    row.user_id,
                    "reservation_update",
                    "رزرو منقضی شد",
                    "فرصت پرداخت تمام شد",
                )

            await db.execute(
                update(Reservation)
                .where(
                    Reservation.status == "confirmed",
                    Reservation.slot_end <= now,
                )
                .values(status="completed")
            )


async def expire_holds_loop() -> None:
    """Run reservation state maintenance once per minute."""
    while True:
        try:
            await expire_holds_once()
        except Exception:
            logger.exception("PETINO reservation maintenance failed")
        await asyncio.sleep(60)
