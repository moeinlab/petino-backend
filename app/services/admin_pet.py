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


from app.schemas.admin import AdminPetCreate, AdminPetPatch


def _pet_dict(pet: Pet):
    return {
        "id": pet.id, "name": pet.name, "species": pet.species, "breed": pet.breed,
        "birth_date": pet.birth_date, "gender": pet.gender, "weight_kg": pet.weight_kg,
        "photo_url": pet.photo_url, "notes": pet.notes, "is_deleted": pet.is_deleted,
        "owner": _owner_dict(pet.owner),
    }


async def list_pets(db: AsyncSession, owner_id=None, species=None, is_deleted=None,
                    page=1, limit=12):
    stmt = select(Pet).options(selectinload(Pet.owner))
    if owner_id is not None:
        stmt = stmt.where(Pet.owner_id == owner_id)
    if species:
        stmt = stmt.where(Pet.species == species)
    if is_deleted is None:
        pass
    else:
        stmt = stmt.where(Pet.is_deleted.is_(is_deleted))
    total = await _count(db, stmt)
    rows = (await db.execute(stmt.order_by(Pet.id.desc())
             .offset((page-1)*limit).limit(limit))).scalars().all()
    return _page_payload([_pet_dict(x) for x in rows], total, page, limit)


async def get_pet(db: AsyncSession, pet_id: int):
    pet = (await db.execute(select(Pet).options(selectinload(Pet.owner))
                            .where(Pet.id == pet_id))).scalar_one_or_none()
    if pet is None:
        fail(404, "NOT_FOUND")
    return _pet_dict(pet)


async def create_pet(db: AsyncSession, data: AdminPetCreate):
    owner = await db.get(User, data.owner_id)
    if owner is None or owner.role != "pet_owner":
        fail(400, "BAD_REQUEST")
    values = data.model_dump(exclude={"owner_id"})
    pet = Pet(owner_id=owner.id, **values)
    db.add(pet)
    await db.commit()
    return await get_pet(db, pet.id)


async def update_pet(db: AsyncSession, pet_id: int, data: AdminPetPatch):
    pet = (await db.execute(select(Pet).where(Pet.id == pet_id)
                            .with_for_update())).scalar_one_or_none()
    if pet is None:
        fail(404, "NOT_FOUND")
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(pet, key, value)
    await db.commit()
    return await get_pet(db, pet_id)


async def delete_pet(db: AsyncSession, pet_id: int):
    pet = (await db.execute(select(Pet).where(Pet.id == pet_id)
                            .with_for_update())).scalar_one_or_none()
    if pet is None:
        fail(404, "NOT_FOUND")
    active = (await db.execute(select(Reservation.id).where(
        Reservation.pet_id == pet_id,
        Reservation.status.in_(("pending_payment", "confirmed"))
    ).limit(1))).scalar_one_or_none()
    if active is not None:
        fail(409, "PET_HAS_ACTIVE_RESERVATION")
    pet.is_deleted = True
    await db.commit()

async def activate_pet(db: AsyncSession, pet_id: int):
    pet = (await db.execute(select(Pet).where(Pet.id == pet_id)
                            .with_for_update())).scalar_one_or_none()
    if pet is None:
        fail(404, "NOT_FOUND")
    if not pet.is_deleted:
        fail(409, "PET_ALREADY_ACTIVE")
    pet.is_deleted = False
    await db.commit()
    return await get_pet(db, pet_id)
