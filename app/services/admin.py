from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.models import Center, User, Service, WorkingHour
from app.schemas.admin import RejectCenterIn
from app.services.centers import center_card, center_out
from app.services.common import notify
from app.utils.errors import fail


async def list_pending_centers(
    db: AsyncSession, page: int, limit: int
) -> dict[str, object]:
    """Return centers awaiting system-admin review."""
    stmt = select(Center).where(Center.status == "pending_review")
    total = int((await db.execute(
        select(func.count()).select_from(stmt.subquery())
    )).scalar_one())
    rows = (await db.execute(
        stmt.order_by(Center.created_at)
        .offset((page - 1) * limit)
        .limit(limit)
    )).scalars().all()
    return {
        "items": [{**center_card(center), "status": center.status} for center in rows],
        "total": total,
        "page": page,
        "limit": limit,
    }


async def get_admin_center(db: AsyncSession, center_id: int) -> dict[str, object]:
    """Return a center and its documents for system-admin review."""
    result = await db.execute(
        select(Center)
        .options(selectinload(Center.documents))
        .where(Center.id == center_id)
    )
    center = result.scalar_one_or_none()
    if center is None:
        fail(404, "NOT_FOUND")
    return center_out(center)


async def approve_center(db: AsyncSession, center_id: int) -> dict[str, str]:
    """Approve a center awaiting review and notify its owner."""
    center_result = await db.execute(
        select(Center)
        .options(selectinload(Center.owner), selectinload(Center.documents))
        .where(Center.id == center_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    center = center_result.scalar_one_or_none()
    if center is None:
        fail(404, "NOT_FOUND")
    if center.status != "pending_review":
        fail(409, "INVALID_STATUS")

    owner = center.owner
    required_center_fields = [
        center.name, center.description, center.phone,
        center.address_text, center.city,
    ]
    required_owner_fields = [
        owner.full_name, owner.username, owner.email, owner.phone,
    ]
    working_day = (await db.execute(
        select(WorkingHour.id).where(
            WorkingHour.center_id == center.id,
            WorkingHour.is_closed.is_(False),
            WorkingHour.open_time < WorkingHour.close_time,
        ).limit(1)
    )).scalar_one_or_none()
    active_service = (await db.execute(
        select(Service.id).where(
            Service.center_id == center.id,
            Service.is_active.is_(True),
        ).limit(1)
    )).scalar_one_or_none()
    uploaded_documents = {document.doc_type for document in center.documents}
    if (
        not all(value and value.strip() for value in required_center_fields)
        or not all(value and value.strip() for value in required_owner_fields)
        or working_day is None
        or active_service is None
        or not {"license", "identity"}.issubset(uploaded_documents)
    ):
        fail(409, "CENTER_INCOMPLETE")

    center.status = "approved"
    await notify(
        db, center.owner_id, "system", "مرکز تأیید شد", "مرکز شما تأیید شد"
    )
    await db.commit()
    return {"status": "approved"}


async def reject_center(
    db: AsyncSession, center_id: int, data: RejectCenterIn
) -> dict[str, str]:
    """Reject a center awaiting review and notify its owner."""
    center_result = await db.execute(
        select(Center)
        .where(Center.id == center_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    center = center_result.scalar_one_or_none()
    if center is None:
        fail(404, "NOT_FOUND")
    if center.status != "pending_review":
        fail(409, "INVALID_STATUS")
    center.status = "rejected"
    center.rejection_reason = data.reason
    await notify(
        db, center.owner_id, "system", "مرکز رد شد", data.reason
    )
    await db.commit()
    return {"status": "rejected"}


async def list_users(
    db: AsyncSession, role: str | None, page: int, limit: int
) -> dict[str, object]:
    """Return a filtered, paginated list of users."""
    stmt = select(User)
    if role:
        stmt = stmt.where(User.role == role)
    total = int((await db.execute(
        select(func.count()).select_from(stmt.subquery())
    )).scalar_one())
    rows = (await db.execute(
        stmt.order_by(User.created_at.desc())
        .offset((page - 1) * limit)
        .limit(limit)
    )).scalars().all()
    return {
        "items": [
            {
                "id": user.id,
                "full_name": user.full_name,
                "username": user.username,
                "email": user.email,
                "role": user.role,
                "is_active": user.is_active,
                "created_at": user.created_at.isoformat(),
            }
            for user in rows
        ],
        "total": total,
        "page": page,
        "limit": limit,
    }


async def toggle_user_active(db: AsyncSession, user_id: int) -> dict[str, bool]:
    """Toggle a user's active state."""
    target = await db.get(User, user_id)
    if target is None:
        fail(404, "NOT_FOUND")
    target.is_active = not target.is_active
    await db.commit()
    return {"is_active": target.is_active}
