import secrets
from datetime import date, datetime, timedelta
from typing import Literal
from sqlalchemy import and_, func, or_, select
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.models import (
    BlockedSlot, Center, DailyCapacity, Payment, Pet, Reservation, Service, User, WorkingHour,
)
from app.schemas.reservation import ReservationCreate
from app.services.common import now_local_naive, notify
from app.utils.datetime import petino_weekday
from app.utils.errors import fail


def _active_reservation_filter(now: datetime) -> ColumnElement[bool]:
    return or_(
        Reservation.status == "confirmed",
        and_(
            Reservation.status == "pending_payment",
            Reservation.hold_expires_at.is_not(None),
            Reservation.hold_expires_at > now,
        ),
    )


def validate_slot_in_working_hours(
    start: datetime, duration_minutes: int, working: WorkingHour
) -> datetime:
    """Validate that a requested start matches a generated working-hours slot."""
    if working.is_closed:
        fail(409, "SLOT_TAKEN")
    end = start + timedelta(minutes=duration_minutes)
    opening = datetime.combine(start.date(), working.open_time)
    closing = datetime.combine(start.date(), working.close_time)
    offset_seconds = (start - opening).total_seconds()
    slot_seconds = duration_minutes * 60
    if (
        start < opening
        or end > closing
        or start.second != 0
        or start.microsecond != 0
        or offset_seconds < 0
        or offset_seconds % slot_seconds != 0
    ):
        fail(409, "SLOT_TAKEN")
    return end


def calculate_payment_amount(
    total_price: int, prepayment_amount: int, payment_type: str
) -> int:
    """Return the amount selected by the customer at the payment step."""
    if payment_type == "full":
        return total_price
    if payment_type == "prepayment":
        return prepayment_amount
    fail(422, "VALIDATION_ERROR")


def validate_cancellable_status(status: str) -> None:
    """Only unpaid reservation holds can be cancelled by their owner."""
    if status == "confirmed":
        fail(409, "CANNOT_CANCEL_AFTER_PAYMENT")
    if status != "pending_payment":
        fail(409, "INVALID_STATUS")


async def create_reservation(
    db: AsyncSession, user: User, data: ReservationCreate
) -> Reservation:
    """Atomically hold an available service slot and notify the owner."""
    async with db.begin():
        pet = await db.get(Pet, data.pet_id)
        if pet is None or pet.owner_id != user.id or pet.is_deleted:
            fail(400, "PET_NOT_OWNED")

        # Serialize slot allocation and service edits using the same service-row lock.
        service_result = await db.execute(
            select(Service)
            .where(Service.id == data.service_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        locked_service = service_result.scalar_one_or_none()
        if locked_service is None or not locked_service.is_active:
            fail(400, "SERVICE_INACTIVE")
        center_result = await db.execute(
            select(Center).where(Center.id == locked_service.center_id).with_for_update()
        )
        center = center_result.scalar_one_or_none()
        if center is None or center.status != "approved":
            fail(409, "CENTER_SUSPENDED" if center is not None and center.status == "suspended" else "CENTER_NOT_APPROVED")

        if center.type == "boarding":
            if data.start_date is None or data.end_date is None or data.slot_start is not None:
                fail(422, "VALIDATION_ERROR")
            today = now_local_naive().date()
            if data.start_date < today or data.start_date >= data.end_date:
                fail(422, "VALIDATION_ERROR")
            rows = (await db.execute(
                select(DailyCapacity).where(
                    DailyCapacity.service_id == locked_service.id,
                    DailyCapacity.date >= data.start_date,
                    DailyCapacity.date < data.end_date,
                ).order_by(DailyCapacity.date).with_for_update()
            )).scalars().all()
            nights = (data.end_date - data.start_date).days
            if len(rows) != nights:
                fail(409, "DAILY_CAPACITY_NOT_DEFINED")
            for capacity_row in rows:
                if (locked_service.daily_capacity is not None and
                        capacity_row.capacity > locked_service.daily_capacity):
                    fail(409, "DAILY_CAPACITY_EXCEEDS_SERVICE_LIMIT")
                if capacity_row.reserved_count >= capacity_row.capacity:
                    fail(409, "DAILY_CAPACITY_FULL")
            for capacity_row in rows:
                capacity_row.reserved_count += 1
            total = locked_service.price * nights
            prepayment = round(total * settings.PREPAYMENT_PERCENT / 100)
            now = now_local_naive()
            reservation = Reservation(
                user_id=user.id, center_id=center.id, service_id=locked_service.id,
                pet_id=pet.id, start_date=data.start_date, end_date=data.end_date,
                slot_start=None, slot_end=None, status="pending_payment",
                payment_type="prepayment",
                total_price=total, prepayment_amount=prepayment,
                hold_expires_at=now + timedelta(minutes=settings.HOLD_MINUTES),
            )
            db.add(reservation)
            await db.flush()
            await notify(db, user.id, "reservation_update", "رزرو ایجاد شد",
                         "رزرو شما در انتظار پرداخت است")
            reservation_id = reservation.id
        else:
            if data.slot_start is None or data.start_date is not None or data.end_date is not None:
                fail(422, "VALIDATION_ERROR")
            if locked_service.duration_minutes is None or locked_service.capacity_per_slot is None:
                fail(409, "SERVICE_CONFIGURATION_INVALID")
            start = data.slot_start.replace(tzinfo=None)
            now = now_local_naive()
            if start < now:
                fail(422, "VALIDATION_ERROR")
            weekday = petino_weekday(start.date())
            working = (await db.execute(
                select(WorkingHour).where(
                    WorkingHour.center_id == center.id,
                    WorkingHour.day_of_week == weekday,
                )
            )).scalar_one_or_none()
            if working is None:
                fail(409, "SLOT_TAKEN")
            end = validate_slot_in_working_hours(
                start, locked_service.duration_minutes, working
            )

            blocked = (await db.execute(
                select(BlockedSlot.id).where(
                    BlockedSlot.service_id == locked_service.id,
                    BlockedSlot.start_time < end,
                    BlockedSlot.end_time > start,
                ).limit(1)
            )).scalar_one_or_none()
            if blocked is not None:
                fail(409, "SLOT_TAKEN")

            count = int((await db.execute(
                select(func.count(Reservation.id)).where(
                    Reservation.service_id == locked_service.id,
                    _active_reservation_filter(now),
                    Reservation.slot_start < end,
                    Reservation.slot_end > start,
                )
            )).scalar_one())
            if count >= locked_service.capacity_per_slot:
                fail(409, "SLOT_FULL")

            total = locked_service.price
            prepayment = round(total * settings.PREPAYMENT_PERCENT / 100)
            reservation = Reservation(
                user_id=user.id,
                center_id=center.id,
                service_id=locked_service.id,
                pet_id=pet.id,
                slot_start=start,
                slot_end=end,
                status="pending_payment",
                payment_type="prepayment",
                total_price=total,
                prepayment_amount=prepayment,
                hold_expires_at=now + timedelta(minutes=settings.HOLD_MINUTES),
            )
            db.add(reservation)
            await db.flush()
            await notify(
                db, user.id, "reservation_update",
                "رزرو ایجاد شد", "رزرو شما در انتظار پرداخت است",
            )
            reservation_id = reservation.id
    return await load_reservation(db, reservation_id)


async def list_user_reservations(
    db: AsyncSession,
    user: User,
    status_filter: str | None,
    page: int,
    limit: int,
) -> dict[str, object]:
    """Return the current owner's filtered, paginated reservations."""
    stmt = select(Reservation).where(Reservation.user_id == user.id)
    if status_filter:
        stmt = stmt.where(Reservation.status == status_filter)
    total = int((await db.execute(
        select(func.count()).select_from(stmt.subquery())
    )).scalar_one())
    result = await db.execute(
        stmt.options(
            selectinload(Reservation.center),
            selectinload(Reservation.service),
            selectinload(Reservation.pet),
        )
        .order_by(Reservation.created_at.desc())
        .offset((page - 1) * limit)
        .limit(limit)
    )
    return {
        "items": list(result.scalars().all()),
        "total": total,
        "page": page,
        "limit": limit,
    }


async def load_reservation(
    db: AsyncSession, reservation_id: int
) -> Reservation:
    """Load a reservation with the related response entities."""
    result = await db.execute(
        select(Reservation)
        .options(
            selectinload(Reservation.center),
            selectinload(Reservation.service),
            selectinload(Reservation.pet),
        )
        .where(Reservation.id == reservation_id)
    )
    reservation = result.scalar_one_or_none()
    if reservation is None:
        fail(404, "NOT_FOUND")
    return reservation


async def get_user_reservation(
    db: AsyncSession, user: User, reservation_id: int
) -> Reservation:
    """Load a reservation and enforce owner access."""
    reservation = await load_reservation(db, reservation_id)
    if reservation.user_id != user.id:
        fail(403, "FORBIDDEN")
    return reservation


async def make_payment_link(
    db: AsyncSession, user: User, reservation_id: int, payment_type: str
) -> str:
    """Create the frontend mock-gateway URL for an active reservation hold."""
    async with db.begin():
        reservation = await db.get(
            Reservation, reservation_id, with_for_update=True
        )
        if reservation is None:
            fail(404, "NOT_FOUND")
        if reservation.user_id != user.id:
            fail(403, "FORBIDDEN")
        if reservation.status == "expired":
            fail(409, "HOLD_EXPIRED")
        if reservation.status != "pending_payment":
            fail(409, "INVALID_STATUS")
        if payment_type not in ("full", "prepayment"):
            fail(422, "VALIDATION_ERROR")
        reservation.payment_type = payment_type
        if (
            reservation.hold_expires_at is None
            or reservation.hold_expires_at <= now_local_naive()
        ):
            fail(409, "HOLD_EXPIRED")

        # Phase 1 deliberately does not persist the mock token.
        token = secrets.token_urlsafe(24)
    return f"/mock-gateway?reservation_id={reservation_id}&token={token}"


async def verify_payment(
    db: AsyncSession,
    user: User,
    reservation_id: int,
    gateway_token: str,
    success: bool,
) -> tuple[Literal["confirmed", "refund_needed", "pending_payment"], Reservation]:
    """Apply a mock gateway result; the phase-one token is intentionally stateless."""
    del gateway_token  # The Phase 1 specification explicitly says not to persist/verify it.
    async with db.begin():
        reservation = await db.get(
            Reservation, reservation_id, with_for_update=True
        )
        if reservation is None:
            fail(404, "NOT_FOUND")
        if reservation.user_id != user.id:
            fail(403, "FORBIDDEN")

        if reservation.status not in ("pending_payment", "expired"):
            fail(400, "INVALID_TOKEN")

        if not success:
            if reservation.status == "expired":
                fail(400, "INVALID_TOKEN")
            final_status: Literal[
                "confirmed", "refund_needed", "pending_payment"
            ] = "pending_payment"
        else:
            valid_hold = (
                reservation.status == "pending_payment"
                and reservation.hold_expires_at is not None
                and reservation.hold_expires_at > now_local_naive()
            )
            if valid_hold:
                reservation.status = "confirmed"
                payment_amount = calculate_payment_amount(
                    reservation.total_price,
                    reservation.prepayment_amount,
                    reservation.payment_type,
                )
                reservation.paid_amount = payment_amount
                payment_status = "success"
                final_status = "confirmed"
                title = "پرداخت موفق"
                body = "رزرو شما قطعی شد"
            else:
                reservation.status = "refund_needed"
                payment_amount = calculate_payment_amount(
                    reservation.total_price,
                    reservation.prepayment_amount,
                    reservation.payment_type,
                )
                reservation.paid_amount = None
                payment_status = "refunded"
                final_status = "refund_needed"
                title = "نیاز به بازپرداخت"
                body = "پرداخت پس از انقضای مهلت رزرو انجام شد"

            db.add(Payment(
                reservation_id=reservation.id,
                amount=payment_amount,
                method="online_gateway",
                status=payment_status,
                gateway_ref=None,
            ))
            await notify(db, user.id, "reservation_update", title, body)

    return final_status, await load_reservation(db, reservation_id)


async def cancel_reservation(
    db: AsyncSession,
    user: User,
    reservation_id: int,
    reason: str | None,
) -> tuple[int, int]:
    """Cancel an unpaid reservation and release its held capacity."""
    async with db.begin():
        reservation = await db.get(
            Reservation, reservation_id, with_for_update=True
        )
        if reservation is None:
            fail(404, "NOT_FOUND")
        if reservation.user_id != user.id:
            fail(403, "FORBIDDEN")
        validate_cancellable_status(reservation.status)

        # Boarding holds reserve one unit on every date in [start_date, end_date).
        # Release those units when an unpaid reservation is cancelled.
        if reservation.start_date is not None and reservation.end_date is not None:
            capacities = (await db.execute(
                select(DailyCapacity).where(
                    DailyCapacity.service_id == reservation.service_id,
                    DailyCapacity.date >= reservation.start_date,
                    DailyCapacity.date < reservation.end_date,
                ).order_by(DailyCapacity.date).with_for_update()
            )).scalars().all()
            for capacity in capacities:
                capacity.reserved_count = max(0, capacity.reserved_count - 1)

        refund, percentage = 0, 0
        reservation.status = "cancelled"
        reservation.cancel_reason = reason
        await notify(
            db, user.id, "reservation_update",
            "رزرو لغو شد", "رزرو شما لغو شد",
        )
    return refund, percentage
