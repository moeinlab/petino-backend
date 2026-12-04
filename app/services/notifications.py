from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import Notification, User
from app.utils.errors import fail


async def list_notifications(
    db: AsyncSession, user: User, page: int, limit: int
) -> dict[str, object]:
    """Return the current user's paginated notifications."""
    stmt = select(Notification).where(Notification.user_id == user.id)
    total = int((await db.execute(
        select(func.count()).select_from(stmt.subquery())
    )).scalar_one())
    rows = (await db.execute(
        stmt.order_by(Notification.created_at.desc())
        .offset((page - 1) * limit)
        .limit(limit)
    )).scalars().all()
    return {
        "items": list(rows),
        "total": total,
        "page": page,
        "limit": limit,
    }


async def mark_notification_read(
    db: AsyncSession, user: User, notification_id: int
) -> None:
    """Mark one notification as read after checking ownership."""
    item = await db.get(Notification, notification_id)
    if item is None or item.user_id != user.id:
        fail(404, "NOT_FOUND")
    item.is_read = True
    await db.commit()


async def mark_all_notifications_read(db: AsyncSession, user: User) -> None:
    """Mark every notification belonging to the user as read."""
    await db.execute(
        update(Notification)
        .where(Notification.user_id == user.id, Notification.is_read.is_(False))
        .values(is_read=True)
    )
    await db.commit()


async def get_unread_count(db: AsyncSession, user: User) -> dict[str, int]:
    """Count unread notifications belonging to the user."""
    count = int((await db.execute(
        select(func.count(Notification.id)).where(
            Notification.user_id == user.id,
            Notification.is_read.is_(False),
        )
    )).scalar_one())
    return {"count": count}
