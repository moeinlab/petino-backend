from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from app.schemas.common import ORMModel

ReservationStatus = Literal["pending_payment", "confirmed", "completed", "cancelled", "expired", "refund_needed"]

class ReservationCreate(BaseModel):
    service_id: int
    pet_id: int
    slot_start: datetime

class ReservationCancel(BaseModel):
    reason: str | None = None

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
    slot_start: datetime
    slot_end: datetime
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
