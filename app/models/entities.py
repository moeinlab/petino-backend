from __future__ import annotations
from datetime import datetime, date, time, timezone
from sqlalchemy import (
    Boolean, CheckConstraint, Date, DateTime, Float, ForeignKey, Index,
    Integer, JSON, String, Text, Time, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base

def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)

class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("(role = 'center_admin' AND center_type IS NOT NULL) OR (role != 'center_admin' AND center_type IS NULL)", name="ck_user_center_type_role"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(100))
    username: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(30), index=True)
    center_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    photo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    center: Mapped[Center | None] = relationship(back_populates="owner", uselist=False, lazy="selectin")
    pets: Mapped[list[Pet]] = relationship(back_populates="owner", lazy="selectin")
    reservations: Mapped[list[Reservation]] = relationship(back_populates="user", lazy="selectin")
    notifications: Mapped[list[Notification]] = relationship(back_populates="user", lazy="selectin")

class Center(Base):
    __tablename__ = "centers"
    __table_args__ = (Index("ix_centers_status_type_city", "status", "type", "city"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    type: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text)
    phone: Mapped[str] = mapped_column(String(40))
    address_text: Mapped[str] = mapped_column(Text)
    city: Mapped[str] = mapped_column(String(100), index=True)
    photo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="draft", index=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    owner: Mapped[User] = relationship(back_populates="center", lazy="selectin")
    documents: Mapped[list[Document]] = relationship(back_populates="center", cascade="all, delete-orphan", lazy="selectin", order_by="Document.id")
    working_hours: Mapped[list[WorkingHour]] = relationship(back_populates="center", cascade="all, delete-orphan", lazy="selectin", order_by="WorkingHour.day_of_week")
    services: Mapped[list[Service]] = relationship(back_populates="center", cascade="all, delete-orphan", lazy="selectin", order_by="Service.id")

class Document(Base):
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    center_id: Mapped[int] = mapped_column(ForeignKey("centers.id", ondelete="CASCADE"), index=True)
    doc_type: Mapped[str] = mapped_column(String(100))
    file_url: Mapped[str] = mapped_column(String(500))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    center: Mapped[Center] = relationship(back_populates="documents", lazy="selectin")

class WorkingHour(Base):
    __tablename__ = "working_hours"
    __table_args__ = (
        UniqueConstraint("center_id", "day_of_week", name="uq_working_hours_center_day"),
        CheckConstraint("is_closed OR open_time < close_time", name="ck_working_hours_times"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    center_id: Mapped[int] = mapped_column(ForeignKey("centers.id", ondelete="CASCADE"), index=True)
    day_of_week: Mapped[int] = mapped_column(Integer)
    open_time: Mapped[time] = mapped_column(Time)
    close_time: Mapped[time] = mapped_column(Time)
    is_closed: Mapped[bool] = mapped_column(Boolean, default=False)
    center: Mapped[Center] = relationship(back_populates="working_hours", lazy="selectin")

class Service(Base):
    __tablename__ = "services"
    __table_args__ = (Index("ix_services_center_active", "center_id", "is_active"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    center_id: Mapped[int] = mapped_column(ForeignKey("centers.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text)
    photo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    price: Mapped[int] = mapped_column(Integer)
    duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    capacity_per_slot: Mapped[int | None] = mapped_column(Integer, nullable=True, default=1)
    daily_capacity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    payment_methods: Mapped[list[str]] = mapped_column(JSON)
    acceptance_conditions: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    center: Mapped[Center] = relationship(back_populates="services", lazy="selectin")
    blocked_slots: Mapped[list[BlockedSlot]] = relationship(back_populates="service", cascade="all, delete-orphan", lazy="selectin")

class BlockedSlot(Base):
    __tablename__ = "blocked_slots"
    __table_args__ = (Index("ix_blocked_slots_service_start", "service_id", "start_time"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    service_id: Mapped[int] = mapped_column(ForeignKey("services.id", ondelete="CASCADE"), index=True)
    start_time: Mapped[datetime] = mapped_column(DateTime)
    end_time: Mapped[datetime] = mapped_column(DateTime)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    service: Mapped[Service] = relationship(back_populates="blocked_slots", lazy="selectin")

class Pet(Base):
    __tablename__ = "pets"
    __table_args__ = (Index("ix_pets_owner", "owner_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(50))
    species: Mapped[str] = mapped_column(String(20))
    breed: Mapped[str | None] = mapped_column(String(100), nullable=True)
    birth_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    gender: Mapped[str] = mapped_column(String(10))
    weight_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    photo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    owner: Mapped[User] = relationship(back_populates="pets", lazy="selectin")

class Reservation(Base):
    __tablename__ = "reservations"
    __table_args__ = (
        CheckConstraint("payment_type IN ('full', 'prepayment')", name="ck_reservations_payment_type"),
        Index("ix_reservations_service_slot", "service_id", "slot_start", "slot_end"),
        Index("ix_reservations_user_id", "user_id"),
        Index("ix_reservations_center_id", "center_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    center_id: Mapped[int] = mapped_column(ForeignKey("centers.id"))
    service_id: Mapped[int] = mapped_column(ForeignKey("services.id"))
    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id"))
    slot_start: Mapped[datetime | None] = mapped_column(DateTime, index=True, nullable=True)
    slot_end: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="pending_payment", index=True)
    payment_type: Mapped[str] = mapped_column(String(20), default="prepayment", server_default="prepayment")
    total_price: Mapped[int] = mapped_column(Integer)
    prepayment_amount: Mapped[int] = mapped_column(Integer)
    paid_amount: Mapped[int | None] = mapped_column(Integer, nullable=True)
    hold_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    cancel_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    user: Mapped[User] = relationship(back_populates="reservations", lazy="selectin")
    center: Mapped[Center] = relationship(lazy="selectin")
    service: Mapped[Service] = relationship(lazy="selectin")
    pet: Mapped[Pet] = relationship(lazy="selectin")
    payments: Mapped[list[Payment]] = relationship(back_populates="reservation", cascade="all, delete-orphan", lazy="selectin")

class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[int] = mapped_column(primary_key=True)
    reservation_id: Mapped[int] = mapped_column(ForeignKey("reservations.id", ondelete="CASCADE"), index=True)
    amount: Mapped[int] = mapped_column(Integer)
    method: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(20))
    gateway_ref: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    reservation: Mapped[Reservation] = relationship(back_populates="payments", lazy="selectin")

class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_read", "user_id", "is_read"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    user: Mapped[User] = relationship(back_populates="notifications", lazy="selectin")


class DailyCapacity(Base):
    __tablename__ = "daily_capacities"
    __table_args__ = (
        UniqueConstraint("service_id", "date", name="uq_daily_capacities_service_date"),
        Index("ix_daily_capacities_service_date", "service_id", "date"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    service_id: Mapped[int] = mapped_column(ForeignKey("services.id", ondelete="CASCADE"), index=True)
    date: Mapped[date] = mapped_column(Date, nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    reserved_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
