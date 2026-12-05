from datetime import date, datetime, time, timedelta
from pathlib import Path
from uuid import uuid4
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.core.config import settings
from app.models import (
    BlockedSlot, Center, Document, Reservation, Service, User, WorkingHour,
)
from app.schemas.center import (
    BlockedSlotCreate, ServiceCreate, ServicePatch, WorkingHoursReplace,
)
from app.services.centers import get_owned_center
from app.utils.errors import fail


def validate_document_content(
    filename: str | None,
    content_type: str | None,
    content: bytes,
    max_size: int,
) -> str:
    """Validate extension, MIME type, size, and file signature for an upload."""
    suffix = Path(filename or "").suffix.lower()
    allowed = {
        ".pdf": "application/pdf",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
    }
    if suffix not in allowed or content_type != allowed.get(suffix):
        fail(422, "VALIDATION_ERROR")
    if len(content) > max_size or not content:
        fail(422, "VALIDATION_ERROR")
    signatures = {
        ".pdf": content.startswith(b"%PDF-"),
        ".jpg": content.startswith(b"\xff\xd8\xff"),
        ".jpeg": content.startswith(b"\xff\xd8\xff"),
        ".png": content.startswith(b"\x89PNG\r\n\x1a\n"),
    }
    if not signatures.get(suffix, False):
        fail(422, "VALIDATION_ERROR")
    return suffix


async def upload_center_document(
    db: AsyncSession,
    user: User,
    filename: str | None,
    content_type: str | None,
    doc_type: str,
    content: bytes,
) -> dict[str, object]:
    """Validate and persist an uploaded center document."""
    center = await get_owned_center(db, user)
    if not doc_type.strip():
        fail(422, "VALIDATION_ERROR")
    suffix = validate_document_content(
        filename, content_type, content, settings.MAX_UPLOAD_SIZE
    )
    directory = Path(settings.UPLOAD_DIR) / "documents" / str(center.id)
    directory.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid4().hex}{suffix}"
    file_path = directory / stored_name
    file_path.write_bytes(content)
    document = Document(
        center_id=center.id,
        doc_type=doc_type.strip(),
        file_url=f"/uploads/documents/{center.id}/{stored_name}",
    )
    db.add(document)
    try:
        await db.commit()
    except Exception:
        await db.rollback()
        file_path.unlink(missing_ok=True)
        raise
    await db.refresh(document)
    return {
        "id": document.id,
        "doc_type": document.doc_type,
        "file_url": document.file_url,
        "uploaded_at": document.uploaded_at,
    }


async def list_working_hours(db: AsyncSession, user: User) -> dict[str, list[WorkingHour]]:
    """Return the center's seven configured working-hour rows."""
    center = await get_owned_center(db, user)
    rows = (await db.execute(
        select(WorkingHour)
        .where(WorkingHour.center_id == center.id)
        .order_by(WorkingHour.day_of_week)
    )).scalars().all()
    return {"items": list(rows)}


async def replace_working_hours(
    db: AsyncSession, user: User, data: WorkingHoursReplace
) -> dict[str, list[WorkingHour]]:
    """Replace all seven working-hour rows atomically."""
    center = await get_owned_center(db, user)
    await db.execute(
        select(Center).where(Center.id == center.id).with_for_update()
    )
    await db.execute(
        delete(WorkingHour).where(WorkingHour.center_id == center.id)
    )
    for item in data.items:
        db.add(WorkingHour(center_id=center.id, **item.model_dump()))
    await db.commit()
    return await list_working_hours(db, user)


async def list_center_services(db: AsyncSession, user: User) -> dict[str, list[Service]]:
    """Return all services belonging to the current center."""
    center = await get_owned_center(db, user)
    rows = (await db.execute(
        select(Service).where(Service.center_id == center.id).order_by(Service.id)
    )).scalars().all()
    return {"items": list(rows)}


async def create_center_service(
    db: AsyncSession, user: User, data: ServiceCreate
) -> Service:
    """Create a service for the current center."""
    center = await get_owned_center(db, user)
    service = Service(center_id=center.id, **data.model_dump())
    db.add(service)
    await db.commit()
    await db.refresh(service)
    return service


async def update_center_service(
    db: AsyncSession, user: User, service_id: int, data: ServicePatch
) -> Service:
    """Update one service owned by the current center."""
    center = await get_owned_center(db, user)
    service_result = await db.execute(
        select(Service).where(Service.id == service_id).with_for_update()
    )
    service = service_result.scalar_one_or_none()
    if service is None or service.center_id != center.id:
        fail(404, "SERVICE_NOT_FOUND")
    for key, value in data.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(service, key, value)
    await db.commit()
    await db.refresh(service)
    return service


async def deactivate_center_service(
    db: AsyncSession, user: User, service_id: int
) -> None:
    """Soft-delete a service owned by the current center."""
    center = await get_owned_center(db, user)
    service_result = await db.execute(
        select(Service).where(Service.id == service_id).with_for_update()
    )
    service = service_result.scalar_one_or_none()
    if service is None or service.center_id != center.id:
        fail(404, "SERVICE_NOT_FOUND")
    active = (await db.execute(select(Reservation.id).where(
        Reservation.service_id == service.id,
        Reservation.status.in_(("pending_payment", "confirmed")),
    ).limit(1))).scalar_one_or_none()
    if active is not None:
        fail(409, "SERVICE_HAS_ACTIVE_RESERVATION")
    service.is_active = False
    await db.commit()


async def list_blocked_slots(
    db: AsyncSession, user: User
) -> dict[str, list[BlockedSlot]]:
    """Return blocked time ranges for the current center."""
    center = await get_owned_center(db, user)
    rows = (await db.execute(
        select(BlockedSlot)
        .join(Service)
        .where(Service.center_id == center.id)
        .order_by(BlockedSlot.start_time)
    )).scalars().all()
    return {"items": list(rows)}


async def create_blocked_slot(
    db: AsyncSession, user: User, data: BlockedSlotCreate
) -> BlockedSlot:
    """Create a blocked time range for one owned service."""
    center = await get_owned_center(db, user)
    service_result = await db.execute(
        select(Service).where(Service.id == data.service_id).with_for_update()
    )
    service = service_result.scalar_one_or_none()
    if service is None or service.center_id != center.id:
        fail(404, "SERVICE_NOT_FOUND")
    slot = BlockedSlot(**data.model_dump())
    db.add(slot)
    await db.commit()
    await db.refresh(slot)
    return slot


async def delete_blocked_slot(
    db: AsyncSession, user: User, blocked_id: int
) -> None:
    """Delete a blocked time range belonging to the current center."""
    center = await get_owned_center(db, user)
    slot = await db.get(BlockedSlot, blocked_id)
    if slot is None:
        fail(404, "NOT_FOUND")
    service_result = await db.execute(
        select(Service).where(Service.id == slot.service_id).with_for_update()
    )
    service = service_result.scalar_one_or_none()
    if service is None or service.center_id != center.id:
        fail(403, "FORBIDDEN")
    await db.delete(slot)
    await db.commit()


async def list_center_reservations(
    db: AsyncSession,
    user: User,
    status_filter: str | None,
    date_from: date | None,
    date_to: date | None,
    page: int,
    limit: int,
) -> dict[str, object]:
    """Return the current center's filtered, paginated reservations."""
    if date_from and date_to and date_from > date_to:
        fail(400, "BAD_REQUEST")
    center = await get_owned_center(db, user)
    stmt = select(Reservation).where(Reservation.center_id == center.id)
    if status_filter:
        stmt = stmt.where(Reservation.status == status_filter)
    if date_from:
        stmt = stmt.where(
            Reservation.slot_start >= datetime.combine(date_from, time.min)
        )
    if date_to:
        stmt = stmt.where(
            Reservation.slot_start < datetime.combine(
                date_to + timedelta(days=1), time.min
            )
        )
    total = int((await db.execute(
        select(func.count()).select_from(stmt.subquery())
    )).scalar_one())
    result = await db.execute(
        stmt.options(
            selectinload(Reservation.service),
            selectinload(Reservation.pet),
            selectinload(Reservation.user),
        )
        .order_by(Reservation.slot_start.desc())
        .offset((page - 1) * limit)
        .limit(limit)
    )
    return {
        "items": [_center_admin_reservation_dict(row) for row in result.scalars().all()],
        "total": total,
        "page": page,
        "limit": limit,
    }


def _center_admin_reservation_dict(row: Reservation) -> dict[str, object]:
    pet = row.pet
    owner = row.user
    return {
        "id": row.id,
        "status": row.status,
        "slot_start": row.slot_start,
        "slot_end": row.slot_end,
        "total_price": row.total_price,
        "prepayment_amount": row.prepayment_amount,
        "paid_amount": row.paid_amount,
        "created_at": row.created_at,
        "service": {"id": row.service.id, "name": row.service.name,
                    "price": row.service.price},
        "pet": {
            "id": pet.id, "name": pet.name, "species": pet.species,
            "breed": pet.breed, "birth_date": pet.birth_date,
            "gender": pet.gender, "weight_kg": pet.weight_kg, "notes": pet.notes,
        },
        "owner": {"id": owner.id, "full_name": owner.full_name,
                  "phone": owner.phone},
    }


async def get_center_reservation(
    db: AsyncSession, user: User, reservation_id: int
) -> dict[str, object]:
    center = await get_owned_center(db, user)
    result = await db.execute(
        select(Reservation)
        .options(selectinload(Reservation.service), selectinload(Reservation.pet),
                 selectinload(Reservation.user))
        .where(Reservation.id == reservation_id)
    )
    reservation = result.scalar_one_or_none()
    if reservation is None:
        fail(404, "NOT_FOUND")
    if reservation.center_id != center.id:
        fail(403, "FORBIDDEN")
    return _center_admin_reservation_dict(reservation)
