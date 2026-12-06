from datetime import datetime, date, time, timedelta
from sqlalchemy import func, select, or_, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.exc import IntegrityError

from app.models import Center, Document, WorkingHour, Service, Reservation, Payment, Pet, User, DailyCapacity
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


from app.schemas.admin import AdminServiceCreate, AdminServicePatch


def _service_dict(service: Service):
    c = service.center
    return {
        "id": service.id, "center_id": service.center_id, "name": service.name,
        "description": service.description, "price": service.price,
        "duration_minutes": service.duration_minutes,
        "capacity_per_slot": service.capacity_per_slot,
        "daily_capacity": service.daily_capacity,
        "payment_methods": service.payment_methods,
        "acceptance_conditions": service.acceptance_conditions,
        "is_active": service.is_active, "created_at": service.created_at,
        "updated_at": service.updated_at,
        "center": {"id": c.id, "name": c.name, "type": c.type, "city": c.city,
                   "status": c.status, "owner_id": c.owner_id},
    }


async def list_services(db: AsyncSession, center_id=None, city=None, name=None,
                         is_active=None, page=1, limit=12):
    stmt = select(Service).join(Center).options(selectinload(Service.center))
    if center_id is not None:
        stmt = stmt.where(Service.center_id == center_id)
    if city:
        stmt = stmt.where(Center.city.ilike(f"%{city}%"))
    if name:
        stmt = stmt.where(Service.name.ilike(f"%{name}%"))
    if is_active is not None:
        stmt = stmt.where(Service.is_active.is_(is_active))
    total = await _count(db, stmt)
    rows = (await db.execute(stmt.order_by(Service.id.desc())
             .offset((page-1)*limit).limit(limit))).scalars().all()
    return _page_payload([_service_dict(x) for x in rows], total, page, limit)


async def get_service(db: AsyncSession, service_id: int):
    row = (await db.execute(select(Service).options(selectinload(Service.center))
                            .where(Service.id == service_id))).scalar_one_or_none()
    if row is None:
        fail(404, "NOT_FOUND")
    return _service_dict(row)


async def create_service(db: AsyncSession, data: AdminServiceCreate):
    center = await db.get(Center, data.center_id)
    if center is None:
        fail(404, "NOT_FOUND")
    values = data.model_dump()
    if center.type == "boarding":
        if values.get("daily_capacity") is None or values.get("duration_minutes") is not None or values.get("capacity_per_slot") is not None:
            fail(422, "VALIDATION_ERROR")
        values["duration_minutes"] = None
        values["capacity_per_slot"] = None
    else:
        if values.get("duration_minutes") is None or values.get("daily_capacity") is not None:
            fail(422, "VALIDATION_ERROR")
        values["daily_capacity"] = None
        values["capacity_per_slot"] = values.get("capacity_per_slot") or 1
    service = Service(**values)
    db.add(service)
    await db.commit()
    return await get_service(db, service.id)


async def update_service(db: AsyncSession, service_id: int, data: AdminServicePatch):
    service = (await db.execute(select(Service).where(Service.id == service_id)
                                .with_for_update())).scalar_one_or_none()
    if service is None:
        fail(404, "NOT_FOUND")
    values = data.model_dump(exclude_unset=True)
    center = await db.get(Center, service.center_id)
    if center and center.type == "boarding":
        if "duration_minutes" in values or "capacity_per_slot" in values:
            fail(400, "BAD_REQUEST")
        if values.get("daily_capacity") is not None:
            max_row = (await db.execute(select(func.max(DailyCapacity.capacity)).where(DailyCapacity.service_id == service.id))).scalar_one()
            if max_row is not None and max_row > values["daily_capacity"]:
                fail(409, "DAILY_CAPACITY_EXCEEDS_SERVICE_LIMIT")
    elif "daily_capacity" in values:
        fail(400, "BAD_REQUEST")
    if values.get("is_active") is False:
        await _ensure_no_active_service_reservations(db, service_id)
    for key, value in values.items():
        setattr(service, key, value)
    await db.commit()
    return await get_service(db, service_id)


async def _ensure_no_active_service_reservations(db, service_id):
    active = (await db.execute(select(Reservation.id).where(
        Reservation.service_id == service_id,
        Reservation.status.in_(("pending_payment", "confirmed"))
    ).limit(1))).scalar_one_or_none()
    if active is not None:
        fail(409, "SERVICE_HAS_ACTIVE_RESERVATION")


async def deactivate_service(db: AsyncSession, service_id: int):
    service = (await db.execute(select(Service).where(Service.id == service_id)
                                .with_for_update())).scalar_one_or_none()
    if service is None:
        fail(404, "NOT_FOUND")
    await _ensure_no_active_service_reservations(db, service_id)
    service.is_active = False
    await db.commit()
