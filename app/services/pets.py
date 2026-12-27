from datetime import date
from pathlib import Path
from uuid import uuid4
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import settings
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


def _remove_pet_image(photo_url: str | None) -> None:
    """Remove only a previous image stored under this app's uploads directory."""
    if not photo_url or not photo_url.startswith("/uploads/images/pets/"):
        return
    root = Path(settings.UPLOAD_DIR).resolve()
    candidate = (root / photo_url.removeprefix("/uploads/")).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return
    try:
        candidate.unlink(missing_ok=True)
    except OSError:
        pass


async def upload_pet_photo(
    db: AsyncSession,
    user: User,
    pet_id: int,
    filename: str | None,
    content_type: str | None,
    content: bytes,
) -> Pet:
    """Replace a pet image after validating ownership and image content."""
    from app.services.center_admin import validate_image_content

    pet = await get_owned_pet(db, user, pet_id)
    suffix = validate_image_content(
        filename, content_type, content, settings.MAX_UPLOAD_SIZE
    )
    directory = Path(settings.UPLOAD_DIR) / "images" / "pets" / str(pet.id)
    directory.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid4().hex}{suffix}"
    file_path = directory / stored_name
    file_path.write_bytes(content)
    previous_url = pet.photo_url
    pet.photo_url = f"/uploads/images/pets/{pet.id}/{stored_name}"
    try:
        await db.commit()
    except Exception:
        await db.rollback()
        file_path.unlink(missing_ok=True)
        raise
    await db.refresh(pet)
    if previous_url != pet.photo_url:
        _remove_pet_image(previous_url)
    return pet


async def delete_pet_photo(db: AsyncSession, user: User, pet_id: int) -> Pet:
    """Delete a pet image without deleting the pet."""
    pet = await get_owned_pet(db, user, pet_id)
    previous_url = pet.photo_url
    if not previous_url:
        return pet
    pet.photo_url = None
    await db.commit()
    await db.refresh(pet)
    _remove_pet_image(previous_url)
    return pet
