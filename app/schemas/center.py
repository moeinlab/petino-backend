from datetime import date, time, datetime
from datetime import date as Date
from typing import Literal, Self
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from app.schemas.common import ORMModel

class WorkingHourIn(BaseModel):
    day_of_week: int = Field(ge=0, le=6)
    open_time: time
    close_time: time
    is_closed: bool = False
    @model_validator(mode="after")
    def valid_hours(self) -> Self:
        if not self.is_closed and self.open_time >= self.close_time:
            raise ValueError("open_time must be before close_time")
        return self

class WorkingHoursReplace(BaseModel):
    items: list[WorkingHourIn] = Field(min_length=7, max_length=7)
    @model_validator(mode="after")
    def seven_unique_days(self) -> Self:
        if {x.day_of_week for x in self.items} != set(range(7)):
            raise ValueError("exactly one item for each day is required")
        return self

class CenterCreate(BaseModel):
    type: Literal["vet", "grooming", "boarding", "daycare"]
    name: str = Field(min_length=1, max_length=160)
    description: str
    phone: str = Field(max_length=40)
    address_text: str
    city: str = Field(max_length=100)

class CenterPatch(BaseModel):
    type: Literal["vet", "grooming", "boarding", "daycare"] | None = None
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = None
    phone: str | None = Field(default=None, max_length=40)
    address_text: str | None = None
    city: str | None = Field(default=None, max_length=100)

    @field_validator(
        "type", "name", "description", "phone", "address_text", "city",
        mode="before",
    )
    @classmethod
    def supplied_values_cannot_be_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("provided fields cannot be null")
        return value

class DocumentOut(ORMModel):
    id: int
    doc_type: str
    file_url: str
    uploaded_at: datetime

class WorkingHourOut(ORMModel):
    day_of_week: int
    open_time: time
    close_time: time
    is_closed: bool

class CenterCard(BaseModel):
    id: int
    name: str
    type: str
    city: str
    address_text: str
    photo_url: str | None
    rating_avg: float | None = None
    rating_count: int = 0

class CenterOut(BaseModel):
    id: int
    type: str
    name: str
    description: str
    phone: str
    address_text: str
    city: str
    photo_url: str | None
    status: str
    rejection_reason: str | None = None
    documents: list[DocumentOut] = Field(default_factory=list)

class PublicCenterDetail(BaseModel):
    id: int
    name: str
    type: str
    description: str
    phone: str
    address_text: str
    city: str
    photo_url: str | None
    rating_avg: float | None = None
    rating_count: int = 0
    working_hours: list[WorkingHourOut]
    acceptance_conditions: str

class ServiceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str
    price: int = Field(gt=0)
    duration_minutes: int | None = Field(default=None, ge=15, le=480)
    capacity_per_slot: int | None = Field(default=None, ge=1, le=10)
    daily_capacity: int | None = Field(default=None, gt=0)
    payment_methods: list[Literal["online", "in_person"]] = Field(min_length=1)
    acceptance_conditions: str = ""
    @model_validator(mode="after")
    def validate_capacity_fields(self) -> Self:
        if self.duration_minutes is not None and self.duration_minutes % 15:
            raise ValueError("duration_minutes must be multiple of 15")
        return self

class ServicePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = None
    price: int | None = Field(default=None, gt=0)
    duration_minutes: int | None = Field(default=None, ge=15, le=480)
    capacity_per_slot: int | None = Field(default=None, ge=1, le=10)
    daily_capacity: int | None = Field(default=None, gt=0)
    payment_methods: list[Literal["online", "in_person"]] | None = Field(default=None, min_length=1)
    acceptance_conditions: str | None = None
    @model_validator(mode="after")
    def duration_multiple(self) -> Self:
        if self.duration_minutes is not None and self.duration_minutes % 15:
            raise ValueError("duration_minutes must be multiple of 15")
        return self

    @field_validator(
        "name", "description", "price", "duration_minutes",
        "capacity_per_slot", "daily_capacity", "payment_methods", "acceptance_conditions",
        mode="before",
    )
    @classmethod
    def supplied_values_cannot_be_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("provided fields cannot be null")
        return value

class ServiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    center_id: int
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

class PublicServiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    center_id: int
    name: str
    description: str
    photo_url: str | None = None
    price: int
    duration_minutes: int | None = None
    capacity_per_slot: int | None = None
    daily_capacity: int | None = None
    payment_methods: list[str]

class AdminServiceOut(PublicServiceOut):
    model_config = ConfigDict(from_attributes=True)
    acceptance_conditions: str
    is_active: bool

class ServiceList(BaseModel):
    items: list[PublicServiceOut]

class AdminServiceList(BaseModel):
    items: list[AdminServiceOut]

class BlockedSlotCreate(BaseModel):
    service_id: int
    start_time: datetime
    end_time: datetime
    reason: str | None = Field(default=None, max_length=500)
    @model_validator(mode="after")
    def valid_range(self) -> Self:
        if self.start_time >= self.end_time:
            raise ValueError("start_time must be before end_time")
        return self

class BlockedSlotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    service_id: int
    start_time: datetime
    end_time: datetime
    reason: str | None

class AvailabilitySlot(BaseModel):
    start_time: str
    end_time: str
    is_available: bool

class DailyCapacityAvailability(BaseModel):
    date: date
    capacity: int
    reserved_count: int
    is_available: bool

class AvailabilityOut(BaseModel):
    date: Date | None = None
    slots: list[AvailabilitySlot] = Field(default_factory=list)
    start_date: Date | None = None
    end_date: Date | None = None
    is_available: bool | None = None
    daily_capacities: list[DailyCapacityAvailability] = Field(default_factory=list)

class CenterPage(BaseModel):
    items: list[CenterCard]
    total: int
    page: int
    limit: int


class CenterCitiesOut(BaseModel):
    cities: list[str]


class WorkingHoursOut(BaseModel):
    items: list[WorkingHourOut]


class BlockedSlotList(BaseModel):
    items: list[BlockedSlotOut]


class StatusOut(BaseModel):
    status: str
