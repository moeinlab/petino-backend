from datetime import date, datetime, time, timedelta
from pathlib import Path
from uuid import uuid4
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.core.config import settings
from app.models import (
    BlockedSlot, Center, DailyCapacity, Document, Reservation, Service, User, WorkingHour,
)
from app.schemas.center import (
    BlockedSlotCreate, ServiceCreate, ServicePatch, WorkingHoursReplace,
)
from app.services.centers import get_owned_center
from app.utils.errors import fail
from app.utils.datetime import petino_weekday
from app.schemas.daily_capacity import DailyCapacityCreate, DailyCapacityPatch, DailyCapacityBulk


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


async def delete_center_document(db: AsyncSession, user: User, document_id: int) -> None:
    """Delete one document belonging to the current center and its stored file."""
    center = await get_owned_center(db, user)
    if center.status not in ("draft", "rejected"):
        fail(409, "CENTER_DOCUMENTS_LOCKED")
    document = (await db.execute(
        select(Document).where(
            Document.id == document_id,
            Document.center_id == center.id,
        ).with_for_update()
    )).scalar_one_or_none()
    if document is None:
        fail(404, "DOCUMENT_NOT_FOUND")

    file_url = document.file_url
    await db.delete(document)
    await db.commit()

    expected_prefix = f"/uploads/documents/{center.id}/"
    if file_url.startswith(expected_prefix):
        root = Path(settings.UPLOAD_DIR).resolve()
        directory = (root / "documents" / str(center.id)).resolve()
        candidate = (root / file_url.removeprefix("/uploads/")).resolve()
        try:
            candidate.relative_to(directory)
            candidate.unlink(missing_ok=True)
        except (ValueError, OSError):
            pass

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
    if center.status not in ("draft", "rejected"):
        fail(409, "CENTER_DOCUMENTS_LOCKED")
    if doc_type.strip() not in {"license", "identity"}:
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


def validate_image_content(filename: str | None, content_type: str | None, content: bytes, max_size: int) -> str:
    """Validate a supported image by extension, MIME type, size, and signature."""
    suffix = Path(filename or "").suffix.lower()
    allowed = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
    if suffix not in allowed or content_type != allowed.get(suffix) or not content or len(content) > max_size:
        fail(422, "VALIDATION_ERROR")
    signatures = {
        ".jpg": content.startswith(b"\xff\xd8\xff"),
        ".jpeg": content.startswith(b"\xff\xd8\xff"),
        ".png": content.startswith(b"\x89PNG\r\n\x1a\n"),
        ".webp": len(content) >= 12 and content.startswith(b"RIFF") and content[8:12] == b"WEBP",
    }
    if not signatures[suffix]:
        fail(422, "VALIDATION_ERROR")
    return suffix


def _remove_previous_image(photo_url: str | None) -> None:
    """Remove only a previous image stored under this app's uploads directory."""
    if not photo_url or not photo_url.startswith("/uploads/images/"):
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
        # The new image is already committed; a stale old file must not fail the upload.
        pass


async def upload_center_photo(db: AsyncSession, user: User, filename: str | None, content_type: str | None, content: bytes) -> Center:
    """Replace the current center's public profile image."""
    center = await get_owned_center(db, user)
    suffix = validate_image_content(filename, content_type, content, settings.MAX_UPLOAD_SIZE)
    directory = Path(settings.UPLOAD_DIR) / "images" / "centers" / str(center.id)
    directory.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid4().hex}{suffix}"
    file_path = directory / stored_name
    file_path.write_bytes(content)
    previous_url = center.photo_url
    center.photo_url = f"/uploads/images/centers/{center.id}/{stored_name}"
    try:
        await db.commit()
    except Exception:
        await db.rollback()
        file_path.unlink(missing_ok=True)
        raise
    await db.refresh(center)
    if previous_url != center.photo_url:
        _remove_previous_image(previous_url)
    return center


async def upload_service_photo(db: AsyncSession, user: User, service_id: int, filename: str | None, content_type: str | None, content: bytes) -> Service:
    """Replace the image for a service owned by the current center."""
    center = await get_owned_center(db, user)
    service = (await db.execute(select(Service).where(Service.id == service_id).with_for_update())).scalar_one_or_none()
    if service is None or service.center_id != center.id:
        fail(404, "SERVICE_NOT_FOUND")
    suffix = validate_image_content(filename, content_type, content, settings.MAX_UPLOAD_SIZE)
    directory = Path(settings.UPLOAD_DIR) / "images" / "services" / str(center.id)
    directory.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid4().hex}{suffix}"
    file_path = directory / stored_name
    file_path.write_bytes(content)
    previous_url = service.photo_url
    service.photo_url = f"/uploads/images/services/{center.id}/{stored_name}"
    try:
        await db.commit()
    except Exception:
        await db.rollback()
        file_path.unlink(missing_ok=True)
        raise
    await db.refresh(service)
    if previous_url != service.photo_url:
        _remove_previous_image(previous_url)
    return service


async def delete_center_photo(db: AsyncSession, user: User) -> Center:
    """Remove the current center's profile image without deleting the center."""
    center = await get_owned_center(db, user)
    previous_url = center.photo_url
    if not previous_url:
        return center
    center.photo_url = None
    await db.commit()
    await db.refresh(center)
    _remove_previous_image(previous_url)
    return center


async def delete_service_photo(db: AsyncSession, user: User, service_id: int) -> Service:
    """Remove a service image after verifying it belongs to the current center."""
    center = await get_owned_center(db, user)
    service = (
        await db.execute(
            select(Service).where(Service.id == service_id).with_for_update()
        )
    ).scalar_one_or_none()
    if service is None or service.center_id != center.id:
        fail(404, "SERVICE_NOT_FOUND")
    previous_url = service.photo_url
    if not previous_url:
        return service
    service.photo_url = None
    await db.commit()
    await db.refresh(service)
    _remove_previous_image(previous_url)
    return service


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
    """Create a time-slot or date-range service for the current center."""
    center = await get_owned_center(db, user)
    values = data.model_dump()
    if center.type == "boarding":
        if values.get("daily_capacity") is None:
            fail(422, "VALIDATION_ERROR")
        if values.get("duration_minutes") is not None or values.get("capacity_per_slot") is not None:
            fail(422, "VALIDATION_ERROR")
        values["duration_minutes"] = None
        values["capacity_per_slot"] = None
    else:
        if values.get("duration_minutes") is None:
            fail(422, "VALIDATION_ERROR")
        values["capacity_per_slot"] = values.get("capacity_per_slot") or 1
        if values.get("daily_capacity") is not None:
            fail(422, "VALIDATION_ERROR")
        values["daily_capacity"] = None
    service = Service(center_id=center.id, **values)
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
    values = data.model_dump(exclude_unset=True)
    if center.type == "boarding":
        if "daily_capacity" in values and values["daily_capacity"] is None:
            fail(422, "VALIDATION_ERROR")
        if "duration_minutes" in values or "capacity_per_slot" in values:
            fail(400, "BAD_REQUEST")
        if values.get("daily_capacity") is not None:
            max_row = (await db.execute(select(func.max(DailyCapacity.capacity)).where(
                DailyCapacity.service_id == service.id))).scalar_one()
            if max_row is not None and max_row > values["daily_capacity"]:
                fail(409, "DAILY_CAPACITY_EXCEEDS_SERVICE_LIMIT")
    else:
        if "daily_capacity" in values:
            fail(400, "BAD_REQUEST")
    for key, value in values.items():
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
    if center.type == "boarding":
        fail(400, "BAD_REQUEST")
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
    if center.type == "boarding":
        fail(400, "BAD_REQUEST")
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
    if center.type == "boarding":
        fail(400, "BAD_REQUEST")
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
            ((Reservation.slot_start >= datetime.combine(date_from, time.min)) | (Reservation.start_date >= date_from))
        )
    if date_to:
        stmt = stmt.where(
            ((Reservation.slot_start < datetime.combine(
                date_to + timedelta(days=1), time.min
            )) | (Reservation.start_date <= date_to))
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
        .order_by(Reservation.created_at.desc())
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
        "start_date": row.start_date,
        "end_date": row.end_date,
        "total_price": row.total_price,
        "prepayment_amount": row.prepayment_amount,
        "payment_type": row.payment_type,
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


async def _owned_boarding_service(db: AsyncSession, user: User, service_id: int) -> Service:
    center = await get_owned_center(db, user)
    service = (await db.execute(select(Service).where(Service.id == service_id))).scalar_one_or_none()
    if service is None or service.center_id != center.id:
        fail(404, "SERVICE_NOT_FOUND")
    if center.type != "boarding" or service.daily_capacity is None:
        fail(400, "BAD_REQUEST")
    return service


def _capacity_dict(row: DailyCapacity) -> dict[str, object]:
    return {"id": row.id, "service_id": row.service_id, "date": row.date,
            "capacity": row.capacity, "reserved_count": row.reserved_count}


async def list_daily_capacities(db: AsyncSession, user: User, service_id: int,
                                date_from: date, date_to: date, page: int, limit: int):
    if date_from > date_to:
        fail(400, "BAD_REQUEST")
    await _owned_boarding_service(db, user, service_id)
    stmt = select(DailyCapacity).where(DailyCapacity.service_id == service_id,
        DailyCapacity.date >= date_from, DailyCapacity.date <= date_to)
    total = int((await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one())
    rows = (await db.execute(stmt.order_by(DailyCapacity.date).offset((page-1)*limit).limit(limit))).scalars().all()
    return {"items": [_capacity_dict(x) for x in rows], "total": total, "page": page, "limit": limit}


async def create_daily_capacity(db: AsyncSession, user: User, data: DailyCapacityCreate):
    service = await _owned_boarding_service(db, user, data.service_id)
    if service.daily_capacity is not None and data.capacity > service.daily_capacity:
        fail(409, "DAILY_CAPACITY_EXCEEDS_SERVICE_LIMIT")
    row = (await db.execute(select(DailyCapacity).where(
        DailyCapacity.service_id == data.service_id, DailyCapacity.date == data.date
    ).with_for_update())).scalar_one_or_none()
    if row is not None:
        fail(409, "DAILY_CAPACITY_ALREADY_EXISTS")
    row = DailyCapacity(service_id=data.service_id, date=data.date, capacity=data.capacity, reserved_count=0)
    db.add(row); await db.commit(); await db.refresh(row)
    return _capacity_dict(row)


async def update_daily_capacity(db: AsyncSession, user: User, capacity_id: int, data: DailyCapacityPatch):
    center = await get_owned_center(db, user)
    row = (await db.execute(select(DailyCapacity).where(DailyCapacity.id == capacity_id).with_for_update())).scalar_one_or_none()
    if row is None: fail(404, "NOT_FOUND")
    service = await db.get(Service, row.service_id)
    if service is None or service.center_id != center.id: fail(403, "FORBIDDEN")
    if service.daily_capacity is not None and data.capacity > service.daily_capacity:
        fail(409, "DAILY_CAPACITY_EXCEEDS_SERVICE_LIMIT")
    if data.capacity < row.reserved_count: fail(409, "CAPACITY_BELOW_RESERVED_COUNT")
    row.capacity = data.capacity; await db.commit(); await db.refresh(row)
    return _capacity_dict(row)


async def delete_daily_capacity(db: AsyncSession, user: User, capacity_id: int):
    center = await get_owned_center(db, user)
    row = (await db.execute(select(DailyCapacity).where(DailyCapacity.id == capacity_id).with_for_update())).scalar_one_or_none()
    if row is None: fail(404, "NOT_FOUND")
    service = await db.get(Service, row.service_id)
    if service is None or service.center_id != center.id: fail(403, "FORBIDDEN")
    if row.reserved_count > 0: fail(409, "DAILY_CAPACITY_HAS_RESERVATIONS")
    await db.delete(row); await db.commit()


async def bulk_upsert_daily_capacities(db: AsyncSession, user: User, data: DailyCapacityBulk):
    service = await _owned_boarding_service(db, user, data.service_id)
    if service.daily_capacity is not None and data.capacity > service.daily_capacity:
        fail(409, "DAILY_CAPACITY_EXCEEDS_SERVICE_LIMIT")
    created = updated = 0
    current = data.date_from
    while current <= data.date_to:
        if data.days_of_week is None or petino_weekday(current) in data.days_of_week:
            row = (await db.execute(select(DailyCapacity).where(
                DailyCapacity.service_id == data.service_id, DailyCapacity.date == current
            ).with_for_update())).scalar_one_or_none()
            if row is None:
                db.add(DailyCapacity(service_id=data.service_id, date=current, capacity=data.capacity, reserved_count=0))
                created += 1
            else:
                if data.capacity < row.reserved_count:
                    fail(409, "CAPACITY_BELOW_RESERVED_COUNT")
                row.capacity = data.capacity; updated += 1
        current += timedelta(days=1)
    await db.commit()
    return {"created": created, "updated": updated}
