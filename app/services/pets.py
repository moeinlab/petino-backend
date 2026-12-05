from datetime import date
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import Pet, Reservation, User
from app.schemas.pet import PetCreate, PetPatch
from app.utils.errors import fail


async def list_pets(db: AsyncSession, user: User) -> list[Pet]:
    """Return all pets owned by the current user."""
    result = await db.execute(
        select(Pet).where(Pet.owner_id == user.id, Pet.is_deleted.is_(False)).order_by(Pet.id)
    )
    return list(result.scalars().all())


async def create_pet(db: AsyncSession, user: User, data: PetCreate) -> Pet:
    """Create a pet for the current owner."""
    pet = Pet(owner_id=user.id, **data.model_dump())
    db.add(pet)
    await db.commit()
    await db.refresh(pet)
    return pet


async def get_owned_pet(db: AsyncSession, user: User, pet_id: int) -> Pet:
    """Load a pet and enforce ownership."""
    pet = await db.get(Pet, pet_id)
    if pet is None:
        fail(404, "PET_NOT_FOUND")
    if pet.owner_id != user.id:
        fail(403, "FORBIDDEN")
    return pet


async def update_pet(db: AsyncSession, user: User, pet_id: int, data: PetPatch) -> Pet:
    """Update a pet after enforcing ownership."""
    pet = await get_owned_pet(db, user, pet_id)
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(pet, key, value)
    await db.commit()
    await db.refresh(pet)
    return pet


async def delete_pet(db: AsyncSession, user: User, pet_id: int) -> None:
    """Delete a pet after enforcing ownership."""
    pet = await get_owned_pet(db, user, pet_id)
    active_reservation = (await db.execute(
        select(Reservation.id).where(
            Reservation.pet_id == pet.id,
            Reservation.status.in_(("pending_payment", "confirmed")),
        ).limit(1)
    )).scalar_one_or_none()
    if active_reservation is not None:
        fail(409, "PET_HAS_ACTIVE_RESERVATION")
    pet.is_deleted = True
    await db.commit()
