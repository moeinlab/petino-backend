from datetime import datetime, date
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.schemas.common import ORMModel

ReservationStatus = Literal["pending_payment", "confirmed", "completed", "cancelled", "expired", "refund_needed"]

class ReservationCreate(BaseModel):
    service_id: int
    pet_id: int
    slot_start: datetime | None = None
    start_date: date | None = None
    end_date: date | None = None

    @model_validator(mode="after")
    def one_reservation_mode(self):
        timed = self.slot_start is not None
        dated = self.start_date is not None or self.end_date is not None
        if timed == dated:
            raise ValueError("provide either slot_start or start_date and end_date")
        if dated and (self.start_date is None or self.end_date is None or self.start_date >= self.end_date):
            raise ValueError("start_date must be before end_date")
        return self

class ReservationCancel(BaseModel):
    reason: str | None = None

class PayIn(BaseModel):
    payment_type: Literal["full", "prepayment"] = "prepayment"

class VerifyPaymentIn(BaseModel):
    gateway_token: str
    success: bool

class PayOut(BaseModel):
    payment_url: str

class ReservationCenter(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    phone: str

class ReservationService(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    price: int

class ReservationPet(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str

class ReservationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    status: ReservationStatus
    center: ReservationCenter
    service: ReservationService
    pet: ReservationPet
    slot_start: datetime | None = None
    slot_end: datetime | None = None
    start_date: date | None = None
    end_date: date | None = None
    payment_type: Literal["full", "prepayment"] = "prepayment"
    total_price: int
    prepayment_amount: int
    paid_amount: int | None
    hold_expires_at: datetime | None
    cancel_reason: str | None
    created_at: datetime

class ReservationPage(BaseModel):
    items: list[ReservationOut]
    total: int
    page: int
    limit: int

class VerifyPaymentOut(BaseModel):
    status: Literal["confirmed", "refund_needed", "pending_payment"]
    reservation: ReservationOut

class CancelOut(BaseModel):
    status: Literal["cancelled"]
    refund_amount: int
    refund_percentage: int
