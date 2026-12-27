from datetime import datetime, date
from typing import Literal, Self
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator
from app.schemas.center import CenterCard, DocumentOut, WorkingHourOut
from app.schemas.auth import Role, CenterType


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
    phone: str | None = None
    role: Role
    center_type: CenterType | None = None
    is_active: bool
    created_at: datetime


class AdminUserPage(BaseModel):
    items: list[AdminUserOut]
    total: int
    page: int
    limit: int


class ToggleActiveOut(BaseModel):
    is_active: bool


class AdminUserCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    username: str = Field(min_length=3, max_length=30, pattern=r"^[a-zA-Z0-9_]+$")
    email: EmailStr
    phone: str | None = Field(default=None, max_length=20)
    password: str = Field(min_length=8)
    role: Role
    center_type: CenterType | None = None

    @model_validator(mode="after")
    def role_center_type(self) -> Self:
        if (self.role == "center_admin") != (self.center_type is not None):
            raise ValueError("center_type is required only for center_admin")
        return self


class AdminUserPatch(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=100)
    username: str | None = Field(default=None, min_length=3, max_length=30, pattern=r"^[a-zA-Z0-9_]+$")
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=20)
    role: Role | None = None
    center_type: CenterType | None = None

    @field_validator("full_name", "username", "email", "role", "center_type", mode="before")
    @classmethod
    def no_null_for_required_fields(cls, value):
        if value is None:
            raise ValueError("provided values cannot be null")
        return value


class ResetPasswordIn(BaseModel):
    new_password: str = Field(min_length=8)


class AdminOwnerOut(BaseModel):
    id: int
    full_name: str
    username: str
    email: str
    phone: str | None = None
    photo_url: str | None = None


class AdminCenterCreate(BaseModel):
    owner_id: int = Field(gt=0)
    type: CenterType
    name: str = Field(min_length=1, max_length=160)
    description: str
    phone: str = Field(max_length=40)
    address_text: str
    city: str = Field(max_length=100)


class AdminCenterPatch(BaseModel):
    type: CenterType | None = None
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = None
    phone: str | None = Field(default=None, max_length=40)
    address_text: str | None = None
    city: str | None = Field(default=None, max_length=100)
    rejection_reason: str | None = None

    @field_validator("type", "name", "description", "phone", "address_text", "city", mode="before")
    @classmethod
    def reject_nulls(cls, value):
        if value is None:
            raise ValueError("provided values cannot be null")
        return value


class CenterActionIn(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)


class AdminServiceCreate(BaseModel):
    center_id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=160)
    description: str
    price: int = Field(gt=0)
    duration_minutes: int | None = Field(default=None, ge=15, le=480)
    capacity_per_slot: int | None = Field(default=None, ge=1, le=10)
    daily_capacity: int | None = Field(default=None, gt=0)
    payment_methods: list[Literal["online", "in_person"]] = Field(min_length=1)
    acceptance_conditions: str = ""

    @model_validator(mode="after")
    def valid_duration(self) -> Self:
        if self.duration_minutes is not None and self.duration_minutes % 15:
            raise ValueError("duration_minutes must be multiple of 15")
        return self


class AdminServicePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = None
    price: int | None = Field(default=None, gt=0)
    duration_minutes: int | None = Field(default=None, ge=15, le=480)
    capacity_per_slot: int | None = Field(default=None, ge=1, le=10)
    daily_capacity: int | None = Field(default=None, gt=0)
    payment_methods: list[Literal["online", "in_person"]] | None = Field(default=None, min_length=1)
    acceptance_conditions: str | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def valid_duration(self) -> Self:
        if self.duration_minutes is not None and self.duration_minutes % 15:
            raise ValueError("duration_minutes must be multiple of 15")
        return self

    @field_validator("name", "description", "price", "duration_minutes",
                     "capacity_per_slot", "daily_capacity", "payment_methods", "acceptance_conditions",
                     "is_active", mode="before")
    @classmethod
    def patch_values_not_null(cls, value):
        if value is None:
            raise ValueError("provided values cannot be null")
        return value


class AdminPetCreate(BaseModel):
    owner_id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=50)
    species: Literal["dog", "cat", "bird", "rabbit", "other"]
    gender: Literal["male", "female"]
    breed: str | None = Field(default=None, max_length=100)
    birth_date: date | None = None
    weight_kg: float | None = Field(default=None, gt=0, lt=200)
    photo_url: str | None = Field(default=None, max_length=500)
    notes: str | None = None

    @model_validator(mode="after")
    def birth_date_in_past(self) -> Self:
        if self.birth_date and self.birth_date >= date.today():
            raise ValueError("birth_date must be in the past")
        return self


class AdminPetPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=50)
    species: Literal["dog", "cat", "bird", "rabbit", "other"] | None = None
    gender: Literal["male", "female"] | None = None
    breed: str | None = Field(default=None, max_length=100)
    birth_date: date | None = None
    weight_kg: float | None = Field(default=None, gt=0, lt=200)
    photo_url: str | None = Field(default=None, max_length=500)
    notes: str | None = None

    @model_validator(mode="after")
    def birth_date_in_past(self) -> Self:
        if self.birth_date and self.birth_date >= date.today():
            raise ValueError("birth_date must be in the past")
        return self

    @field_validator("name", "species", "gender", mode="before")
    @classmethod
    def required_values_not_null(cls, value):
        if value is None:
            raise ValueError("provided values cannot be null")
        return value


class AdminPetOwnerOut(BaseModel):
    id: int
    full_name: str
    username: str
    email: str
    phone: str | None = None


class AdminPetOut(BaseModel):
    id: int
    name: str
    species: str
    breed: str | None
    birth_date: date | None
    gender: str
    weight_kg: float | None
    photo_url: str | None
    notes: str | None
    is_deleted: bool
    owner: AdminPetOwnerOut


class AdminPetPage(BaseModel):
    items: list[AdminPetOut]
    total: int
    page: int
    limit: int


class AdminCenterServiceSummary(BaseModel):
    id: int
    name: str
    description: str
    photo_url: str | None = None
    price: int
    duration_minutes: int | None = None
    capacity_per_slot: int | None = None
    daily_capacity: int | None = None
    payment_methods: list[str]
    acceptance_conditions: str
    is_active: bool

class AdminCenterOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    owner_id: int
    type: str
    name: str
    description: str
    phone: str
    address_text: str
    city: str
    photo_url: str | None
    status: str
    rejection_reason: str | None
    created_at: datetime
    updated_at: datetime
    owner: AdminOwnerOut
    documents: list[DocumentOut] = Field(default_factory=list)
    working_hours: list[WorkingHourOut] = Field(default_factory=list)
    services: list[AdminCenterServiceSummary] = Field(default_factory=list)


class AdminCenterPageFull(BaseModel):
    items: list[AdminCenterOut]
    total: int
    page: int
    limit: int


class AdminServiceOut(BaseModel):
    id: int
    center_id: int
    name: str
    description: str
    price: int
    duration_minutes: int | None = None
    capacity_per_slot: int | None = None
    daily_capacity: int | None = None
    payment_methods: list[str]
    acceptance_conditions: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
    center: dict


class AdminServicePage(BaseModel):
    items: list[AdminServiceOut]
    total: int
    page: int
    limit: int


class AdminReservationPage(BaseModel):
    items: list[dict]
    total: int
    page: int
    limit: int


class AdminReservationDetail(BaseModel):
    id: int
    status: str
    slot_start: datetime | None = None
    slot_end: datetime | None = None
    start_date: date | None = None
    end_date: date | None = None
    payment_type: Literal["full", "prepayment"] = "prepayment"
    total_price: int
    prepayment_amount: int
    paid_amount: int | None
    created_at: datetime
    center: dict
    service: dict
    pet: dict
    owner: dict
    payments: list[dict] = Field(default_factory=list)


class CenterAdminReservationPet(BaseModel):
    id: int
    name: str
    species: str
    breed: str | None
    birth_date: date | None
    gender: str
    weight_kg: float | None
    notes: str | None


class CenterAdminReservationOut(BaseModel):
    id: int
    status: str
    slot_start: datetime | None = None
    slot_end: datetime | None = None
    start_date: date | None = None
    end_date: date | None = None
    payment_type: Literal["full", "prepayment"] = "prepayment"
    total_price: int
    prepayment_amount: int
    paid_amount: int | None
    created_at: datetime
    service: dict
    pet: CenterAdminReservationPet
    owner: dict


class CenterAdminReservationPage(BaseModel):
    items: list[CenterAdminReservationOut]
    total: int
    page: int
    limit: int
