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
    result = {"id": user.id, "full_name": user.full_name, "username": user.username, "email": user.email, "photo_url": user.photo_url}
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
        "services": [
            {
                "id": service.id,
                "name": service.name,
                "description": service.description,
                "photo_url": service.photo_url,
                "price": service.price,
                "duration_minutes": service.duration_minutes,
                "capacity_per_slot": service.capacity_per_slot,
                "daily_capacity": service.daily_capacity,
                "payment_methods": service.payment_methods,
                "acceptance_conditions": service.acceptance_conditions,
                "is_active": service.is_active,
            }
            for service in center.services
        ],
    }


async def _get_center(db: AsyncSession, center_id: int, lock: bool = False):
    stmt = select(Center).options(
        selectinload(Center.owner), selectinload(Center.documents),
        selectinload(Center.working_hours), selectinload(Center.services),
    ).where(Center.id == center_id)
    if lock:
        stmt = stmt.with_for_update()
    center = (await db.execute(stmt)).scalar_one_or_none()
    if center is None:
        fail(404, "NOT_FOUND")
    return center


from app.schemas.admin import AdminCenterCreate, AdminCenterPatch


async def list_centers(db: AsyncSession, name=None, city=None, center_type=None,
                       status=None, owner_id=None, page=1, limit=12):
    stmt = select(Center).options(selectinload(Center.owner), selectinload(Center.documents),
                                  selectinload(Center.working_hours), selectinload(Center.services))
    if name:
        stmt = stmt.where(Center.name.ilike(f"%{name}%"))
    if city:
        stmt = stmt.where(Center.city.ilike(f"%{city}%"))
    if center_type:
        stmt = stmt.where(Center.type == center_type)
    if status:
        stmt = stmt.where(Center.status == status)
    if owner_id:
        stmt = stmt.where(Center.owner_id == owner_id)
    total = await _count(db, stmt)
    rows = (await db.execute(stmt.order_by(Center.created_at.desc())
             .offset((page-1)*limit).limit(limit))).scalars().all()
    return _page_payload([_center_dict(x) for x in rows], total, page, limit)


async def get_center(db: AsyncSession, center_id: int):
    return _center_dict(await _get_center(db, center_id))


async def create_center(db: AsyncSession, data: AdminCenterCreate):
    owner = await db.get(User, data.owner_id)
    if owner is None or owner.role != "center_admin" or owner.center_type != data.type:
        fail(400, "BAD_REQUEST")
    existing = (await db.execute(select(Center.id).where(Center.owner_id == owner.id))).scalar_one_or_none()
    if existing is not None:
        fail(409, "BAD_REQUEST")
    center = Center(owner_id=owner.id, type=data.type, name=data.name,
                    description=data.description, phone=data.phone,
                    address_text=data.address_text, city=data.city, status="draft")
    db.add(center)
    await db.flush()
    for day in range(7):
        db.add(WorkingHour(center_id=center.id, day_of_week=day,
                           open_time=time(9), close_time=time(18), is_closed=True))
    await db.commit()
    return await get_center(db, center.id)



async def update_center(db: AsyncSession, center_id: int, data: AdminCenterPatch):
    center = await _get_center(db, center_id, lock=True)
    values = data.model_dump(exclude_unset=True)

    # Keep the center type and its owner's center_type synchronized.
    if "type" in values:
        if center.owner.role != "center_admin":
            fail(400, "BAD_REQUEST")

        center.owner.center_type = values["type"]

        # Persist the owner type first to keep both updates compatible
        # with the database constraints.
        await db.flush()

    for key, value in values.items():
        setattr(center, key, value)

    await db.commit()
    return await get_center(db, center_id)



async def suspend_center(db: AsyncSession, center_id: int, reason: str | None):
    center = await _get_center(db, center_id, lock=True)
    if center.status == "suspended":
        fail(409, "ALREADY_SUSPENDED")
    center.status = "suspended"
    if reason:
        center.rejection_reason = reason
    await notify(db, center.owner_id, "system", "مرکز تعلیق شد",
                 reason or "دسترسی مرکز شما موقتاً تعلیق شده است")
    await db.commit()
    return {"status": "suspended"}


async def activate_center(db: AsyncSession, center_id: int):
    center = await _get_center(db, center_id, lock=True)
    if center.status == "approved":
        fail(409, "ALREADY_ACTIVE")
    if center.status != "suspended":
        fail(409, "BAD_REQUEST")
    center.status = "approved"
    center.rejection_reason = None
    await notify(db, center.owner_id, "system", "مرکز فعال شد",
                 "مرکز شما دوباره فعال شده است")
    await db.commit()
    return {"status": "approved"}
