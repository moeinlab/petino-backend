from datetime import date, datetime, time, timedelta
from sqlalchemy import distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.models import Center, DailyCapacity, Service, User, WorkingHour
from app.schemas.center import CenterCreate, CenterPatch
from app.services.availability import build_availability
from app.utils.errors import fail
from app.utils.datetime import petino_weekday


def center_card(center: Center) -> dict[str, object]:
    """Serialize the public summary fields for a center."""
    return {
        "id": center.id,
        "name": center.name,
        "type": center.type,
        "city": center.city,
        "address_text": center.address_text,
        "photo_url": center.photo_url,
        "rating_avg": None,
        "rating_count": 0,
    }


def center_out(center: Center) -> dict[str, object]:
    """Serialize a center for its owner or the system admin."""
    return {
        "id": center.id,
        "type": center.type,
        "name": center.name,
        "description": center.description,
        "phone": center.phone,
        "address_text": center.address_text,
        "city": center.city,
        "photo_url": center.photo_url,
        "status": center.status,
        "rejection_reason": center.rejection_reason,
        "documents": center.documents,
    }


async def get_owned_center(db: AsyncSession, user: User) -> Center:
    """Load the center owned by the supplied center administrator."""
    result = await db.execute(
        select(Center)
        .options(selectinload(Center.documents))
        .where(Center.owner_id == user.id)
    )
    center = result.scalar_one_or_none()
    if center is None:
        fail(404, "CENTER_NOT_FOUND")
    return center


async def list_centers(
    db: AsyncSession,
    center_type: str | None,
    city: str | None,
    open_now: bool | None,
    page: int,
    limit: int,
) -> dict[str, object]:
    """Return approved centers using filters before pagination."""
    stmt = select(Center).where(Center.status == "approved")
    if center_type:
        stmt = stmt.where(Center.type == center_type)
    if city:
        stmt = stmt.where(Center.city == city)

    if open_now:
        now = datetime.now()
        day = petino_weekday(now.date())
        open_center_ids = select(WorkingHour.center_id).where(
            WorkingHour.day_of_week == day,
            WorkingHour.is_closed.is_(False),
            WorkingHour.open_time <= now.time(),
            WorkingHour.close_time > now.time(),
        )
        stmt = stmt.where(Center.id.in_(open_center_ids))

    total = int((await db.execute(
        select(func.count()).select_from(stmt.subquery())
    )).scalar_one())
    rows = (await db.execute(
        stmt.order_by(Center.id.desc())
        .offset((page - 1) * limit)
        .limit(limit)
    )).scalars().all()
    return {
        "items": [center_card(center) for center in rows],
        "total": total,
        "page": page,
        "limit": limit,
    }


async def list_center_cities(db: AsyncSession) -> dict[str, list[str]]:
    """Return distinct cities for approved centers."""
    result = await db.execute(
        select(distinct(Center.city))
        .where(Center.status == "approved")
        .order_by(Center.city)
    )
    return {"cities": list(result.scalars().all())}


async def get_public_center(db: AsyncSession, center_id: int) -> dict[str, object]:
    """Return public details for an approved center."""
    result = await db.execute(
        select(Center)
        .options(selectinload(Center.working_hours), selectinload(Center.services))
        .where(Center.id == center_id, Center.status == "approved")
    )
    center = result.scalar_one_or_none()
    if center is None:
        fail(404, "CENTER_NOT_FOUND")
    acceptance = "؛ ".join(sorted({
        service.acceptance_conditions
        for service in center.services
        if service.is_active and service.acceptance_conditions
    }))
    return {
        "id": center.id,
        "name": center.name,
        "type": center.type,
        "description": center.description,
        "phone": center.phone,
        "address_text": center.address_text,
        "city": center.city,
        "photo_url": center.photo_url,
        "rating_avg": None,
        "rating_count": 0,
        "working_hours": center.working_hours,
        "acceptance_conditions": acceptance,
    }


async def list_public_services(db: AsyncSession, center_id: int) -> list[Service]:
    """Return active services for an approved center."""
    center = await db.get(Center, center_id)
    if center is None or center.status != "approved":
        fail(404, "CENTER_NOT_FOUND")
    result = await db.execute(
        select(Service)
        .where(Service.center_id == center_id, Service.is_active.is_(True))
        .order_by(Service.id)
    )
    return list(result.scalars().all())


async def get_center_availability(
    db: AsyncSession, center_id: int, service_id: int, requested_date: date | None = None,
    start_date: date | None = None, end_date: date | None = None,
) -> dict[str, object]:
    """Return time slots or date-range capacity depending on the center type."""
    center = await db.get(Center, center_id)
    service = await db.get(Service, service_id)
    if (center is None or center.status != "approved" or service is None
            or service.center_id != center_id or not service.is_active):
        fail(404, "SERVICE_NOT_FOUND")
    if center.type == "boarding":
        if start_date is None or end_date is None or start_date >= end_date:
            fail(422, "VALIDATION_ERROR")
        rows = (await db.execute(
            select(DailyCapacity).where(
                DailyCapacity.service_id == service.id,
                DailyCapacity.date >= start_date, DailyCapacity.date < end_date,
            ).order_by(DailyCapacity.date)
        )).scalars().all()
        by_date = {row.date: row for row in rows}
        days = []
        current = start_date
        while current < end_date:
            row = by_date.get(current)
            capacity = row.capacity if row else 0
            reserved = row.reserved_count if row else 0
            days.append({"date": current, "capacity": capacity, "reserved_count": reserved,
                         "is_available": bool(row and reserved < capacity)})
            current += timedelta(days=1)
        return {"start_date": start_date, "end_date": end_date,
                "is_available": bool(days) and all(x["is_available"] for x in days),
                "daily_capacities": days, "slots": []}
    if requested_date is None:
        fail(422, "VALIDATION_ERROR")
    return {"date": requested_date, "slots": await build_availability(db, service, requested_date)}


async def create_owned_center(
    db: AsyncSession, user: User, data: CenterCreate
) -> Center:
    """Create a draft center and its seven closed default working days."""
    if user.center_type != data.type:
        fail(400, "BAD_REQUEST")
    await db.execute(
        select(User).where(User.id == user.id).with_for_update()
    )
    existing = (await db.execute(
        select(Center).where(Center.owner_id == user.id)
    )).scalar_one_or_none()
    if existing is not None:
        fail(409, "CENTER_ALREADY_EXISTS")
    center = Center(owner_id=user.id, **data.model_dump(), status="draft")
    db.add(center)
    await db.flush()
    for day in range(7):
        db.add(WorkingHour(
            center_id=center.id,
            day_of_week=day,
            open_time=time(9),
            close_time=time(18),
            is_closed=True,
        ))
    await db.commit()
    return await get_owned_center(db, user)


async def update_owned_center(
    db: AsyncSession, user: User, data: CenterPatch
) -> Center:
    """Update the current center's editable profile fields."""
    center = await get_owned_center(db, user)
    values = data.model_dump(exclude_unset=True)
    if values.get("type") is not None and values["type"] != user.center_type:
        fail(400, "BAD_REQUEST")
    for key, value in values.items():
        if value is not None:
            setattr(center, key, value)
    await db.commit()
    return await get_owned_center(db, user)


async def submit_owned_center(db: AsyncSession, user: User) -> dict[str, str]:
    """Validate and submit the current center for review."""
    center = await get_owned_center(db, user)
    center = (await db.execute(
        select(Center)
        .where(Center.id == center.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )).scalar_one()
    if center.status not in ("draft", "rejected"):
        fail(409, "INVALID_STATUS")
    hours = (await db.execute(
        select(WorkingHour).where(
            WorkingHour.center_id == center.id,
            WorkingHour.is_closed.is_(False),
            WorkingHour.open_time < WorkingHour.close_time,
        )
    )).scalars().first()
    service = (await db.execute(
        select(Service).where(
            Service.center_id == center.id,
            Service.is_active.is_(True),
        )
    )).scalars().first()
    required = [
        center.name, center.description, center.phone,
        center.address_text, center.city,
    ]
    owner_profile = [user.full_name, user.username, user.email, user.phone]
    required_documents = {"license", "identity"}
    uploaded_documents = {document.doc_type for document in center.documents}
    if (
        not all(value and value.strip() for value in required)
        or not all(value and value.strip() for value in owner_profile)
        or hours is None
        or service is None
        or not required_documents.issubset(uploaded_documents)
    ):
        fail(400, "INCOMPLETE_CENTER")
    center.status = "pending_review"
    center.rejection_reason = None
    await db.commit()
    return {"status": "pending_review"}
