from datetime import datetime, date, time, timedelta
from sqlalchemy import func, select, or_, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.exc import IntegrityError

from app.models import Center, Document, WorkingHour, Service, Reservation, Payment, Pet, User
from app.services.common import notify
from app.core.security import hash_password
from app.utils.errors import fail


def _page_payload(items, total: int, page: int, limit: int):
    return {"items": items, "total": total, "page": page, "limit": limit}


async def _count(db, stmt) -> int:
    return int((await db.execute(select(func.count()).select_from(stmt.order_by(None).subquery()))).scalar_one())


def _owner_dict(user: User, include_phone: bool = True):
    result = {"id": user.id, "full_name": user.full_name, "username": user.username, "email": user.email}
    if include_phone:
        result["phone"] = user.phone
    return result


def _center_dict(center: Center):
    return {
        "id": center.id, "owner_id": center.owner_id, "type": center.type,
        "name": center.name, "description": center.description, "phone": center.phone,
        "address_text": center.address_text, "city": center.city,
        "photo_url": center.photo_url, "status": center.status,
        "rejection_reason": center.rejection_reason,
        "created_at": center.created_at, "updated_at": center.updated_at,
        "owner": _owner_dict(center.owner),
        "documents": list(center.documents),
        "working_hours": list(center.working_hours),
    }


async def _get_center(db: AsyncSession, center_id: int, lock: bool = False):
    stmt = select(Center).options(
        selectinload(Center.owner), selectinload(Center.documents),
        selectinload(Center.working_hours),
    ).where(Center.id == center_id)
    if lock:
        stmt = stmt.with_for_update()
    center = (await db.execute(stmt)).scalar_one_or_none()
    if center is None:
        fail(404, "NOT_FOUND")
    return center


def _reservation_dict(r: Reservation, include_payments=False):
    latest = max(r.payments, key=lambda x: x.created_at) if r.payments else None
    data = {
        "id": r.id, "status": r.status, "slot_start": r.slot_start,
        "slot_end": r.slot_end, "start_date": r.start_date, "end_date": r.end_date,
        "total_price": r.total_price,
        "prepayment_amount": r.prepayment_amount, "payment_type": r.payment_type,
        "paid_amount": r.paid_amount,
        "created_at": r.created_at,
        "center": {"id": r.center.id, "name": r.center.name, "city": r.center.city,
                   "status": r.center.status},
        "service": {"id": r.service.id, "name": r.service.name, "price": r.service.price},
        "pet": {"id": r.pet.id, "name": r.pet.name, "species": r.pet.species,
                "breed": r.pet.breed, "birth_date": r.pet.birth_date,
                "gender": r.pet.gender, "weight_kg": r.pet.weight_kg},
        "owner": _owner_dict(r.user),
        "latest_payment": ({"id": latest.id, "amount": latest.amount,
                            "method": latest.method, "status": latest.status,
                            "gateway_ref": latest.gateway_ref, "created_at": latest.created_at}
                           if latest else None),
    }
    if include_payments:
        data["payments"] = [
            {"id": p.id, "amount": p.amount, "method": p.method,
             "status": p.status, "gateway_ref": p.gateway_ref,
             "created_at": p.created_at}
            for p in sorted(r.payments, key=lambda x: x.created_at)
        ]
    return data


def _reservation_options(stmt):
    return stmt.options(
        selectinload(Reservation.center), selectinload(Reservation.service),
        selectinload(Reservation.pet), selectinload(Reservation.user),
        selectinload(Reservation.payments),
    )


async def list_reservations(db: AsyncSession, center_id=None, user_id=None, pet_id=None,
                            status=None, date_from=None, date_to=None,
                            payment_status=None, page=1, limit=12):
    if date_from and date_to and date_from > date_to:
        fail(400, "BAD_REQUEST")
    stmt = select(Reservation)
    if center_id is not None:
        stmt = stmt.where(Reservation.center_id == center_id)
    if user_id is not None:
        stmt = stmt.where(Reservation.user_id == user_id)
    if pet_id is not None:
        stmt = stmt.where(Reservation.pet_id == pet_id)
    if status:
        stmt = stmt.where(Reservation.status == status)
    if date_from:
        stmt = stmt.where(or_(Reservation.slot_start >= datetime.combine(date_from, time.min), Reservation.start_date >= date_from))
    if date_to:
        stmt = stmt.where(or_(Reservation.slot_start < datetime.combine(date_to + timedelta(days=1), time.min), Reservation.start_date <= date_to))
    if payment_status:
        stmt = stmt.join(Payment).where(Payment.status == payment_status).distinct()
    total = await _count(db, stmt)
    rows = (await db.execute(_reservation_options(stmt).order_by(
        Reservation.created_at.desc()).offset((page-1)*limit).limit(limit))).scalars().unique().all()
    return _page_payload([_reservation_dict(x) for x in rows], total, page, limit)


async def get_reservation(db: AsyncSession, reservation_id: int):
    stmt = _reservation_options(select(Reservation).where(Reservation.id == reservation_id))
    row = (await db.execute(stmt)).scalar_one_or_none()
    if row is None:
        fail(404, "NOT_FOUND")
    return _reservation_dict(row, include_payments=True)
