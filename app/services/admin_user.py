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


from app.schemas.admin import AdminUserCreate, AdminUserPatch


def _user_dict(user: User):
    return {"id": user.id, "full_name": user.full_name, "username": user.username,
            "email": user.email, "phone": user.phone, "role": user.role,
            "center_type": user.center_type, "is_active": user.is_active,
            "created_at": user.created_at}


async def list_users(db: AsyncSession, role=None, is_active=None, search=None,
                     page=1, limit=12):
    stmt = select(User)
    if role:
        stmt = stmt.where(User.role == role)
    if is_active is not None:
        stmt = stmt.where(User.is_active.is_(is_active))
    if search:
        term = f"%{search}%"
        stmt = stmt.where(or_(User.full_name.ilike(term), User.username.ilike(term),
                              User.email.ilike(term), User.phone.ilike(term)))
    total = await _count(db, stmt)
    rows = (await db.execute(stmt.order_by(User.created_at.desc())
             .offset((page-1)*limit).limit(limit))).scalars().all()
    return _page_payload([_user_dict(x) for x in rows], total, page, limit)


async def get_user(db: AsyncSession, user_id: int):
    user = await db.get(User, user_id)
    if user is None:
        fail(404, "NOT_FOUND")
    return _user_dict(user)


async def create_user(db: AsyncSession, data: AdminUserCreate):
    user = User(full_name=data.full_name, username=data.username, email=str(data.email),
                phone=data.phone, password_hash=hash_password(data.password),
                role=data.role, center_type=data.center_type)
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        fail(409, "BAD_REQUEST")
    return await get_user(db, user.id)


async def update_user(db: AsyncSession, current: User, user_id: int, data: AdminUserPatch):
    target = (await db.execute(select(User).where(User.id == user_id)
                               .with_for_update())).scalar_one_or_none()
    if target is None:
        fail(404, "NOT_FOUND")
    values = data.model_dump(exclude_unset=True)
    if "role" in values:
        if target.role == "center_admin" or values["role"] == "center_admin":
            fail(400, "CANNOT_CHANGE_CENTER_ADMIN_ROLE")
        if target.center is not None:
            fail(400, "CANNOT_CHANGE_CENTER_ADMIN_ROLE")
    if "center_type" in values and target.role != "center_admin":
        fail(400, "BAD_REQUEST")
    for key, value in values.items():
        setattr(target, key, str(value) if key == "email" else value)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        fail(409, "BAD_REQUEST")
    return await get_user(db, user_id)


async def toggle_user_active(db: AsyncSession, current: User, user_id: int):
    if current.id == user_id:
        fail(400, "CANNOT_DEACTIVATE_SELF")
    target = await db.get(User, user_id)
    if target is None:
        fail(404, "NOT_FOUND")
    target.is_active = not target.is_active
    await db.commit()
    return {"is_active": target.is_active}


async def reset_password(db: AsyncSession, user_id: int, new_password: str):
    target = await db.get(User, user_id)
    if target is None:
        fail(404, "NOT_FOUND")
    target.password_hash = hash_password(new_password)
    await db.commit()
