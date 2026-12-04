from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import Notification

def now_local_naive() -> datetime:
    """Return the host-local current time as a naive datetime for slot/hold comparisons."""
    return datetime.now()

async def notify(db: AsyncSession, user_id: int, kind: str, title: str, body: str) -> None:
    """Add an in-app notification to the current transaction."""
    db.add(Notification(user_id=user_id, type=kind, title=title, body=body))
