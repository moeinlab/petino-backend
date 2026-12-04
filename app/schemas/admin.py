from pydantic import BaseModel, Field
from app.schemas.center import CenterCard, CenterOut
from app.schemas.auth import Role

class RejectCenterIn(BaseModel):
    reason: str = Field(min_length=1)

class PendingCenterCard(CenterCard):
    status: str

class AdminCenterPage(BaseModel):
    items: list[PendingCenterCard]
    total: int
    page: int
    limit: int

class AdminUserOut(BaseModel):
    id: int
    full_name: str
    username: str
    email: str
    role: Role
    is_active: bool
    created_at: str

class AdminUserPage(BaseModel):
    items: list[AdminUserOut]
    total: int
    page: int
    limit: int


class ToggleActiveOut(BaseModel):
    is_active: bool
