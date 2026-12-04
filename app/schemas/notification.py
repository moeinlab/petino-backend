from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict

class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    type: Literal["reminder", "reservation_update", "system"]
    title: str
    body: str
    is_read: bool
    created_at: datetime

class NotificationPage(BaseModel):
    items: list[NotificationOut]
    total: int
    page: int
    limit: int

class UnreadCount(BaseModel):
    count: int
