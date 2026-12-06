import os
import unittest
from datetime import date, timedelta
from pydantic import ValidationError

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://petino:petino_pass@localhost:5432/petino",
)
os.environ.setdefault("JWT_SECRET", "test-secret-for-petino-unit-tests")

from app.models import DailyCapacity, Reservation, Service
from app.schemas.auth import RegisterIn
from app.schemas.center import ServiceCreate
from app.schemas.daily_capacity import DailyCapacityBulk, DailyCapacityCreate
from app.schemas.reservation import ReservationCreate, PayIn


class BoardingDaycareSchemaTests(unittest.TestCase):
    def test_boarding_and_daycare_are_valid_center_types(self):
        for center_type in ("boarding", "daycare"):
            data = RegisterIn(
                full_name="Center Admin",
                username=f"center_{center_type}",
                email=f"{center_type}@example.com",
                password="password123",
                role="center_admin",
                center_type=center_type,
            )
            self.assertEqual(data.center_type, center_type)

    def test_boarding_service_can_omit_slot_duration_and_capacity(self):
        service = ServiceCreate(
            name="Pet boarding",
            description="Daily boarding",
            price=500000,
            daily_capacity=8,
            payment_methods=["online"],
        )
        self.assertEqual(service.daily_capacity, 8)
        self.assertIsNone(service.duration_minutes)
        self.assertIsNone(service.capacity_per_slot)

    def test_daycare_service_supports_hourly_configuration(self):
        service = ServiceCreate(
            name="Pet daycare",
            description="Hourly daycare",
            price=100000,
            duration_minutes=60,
            capacity_per_slot=4,
            payment_methods=["online"],
        )
        self.assertEqual(service.duration_minutes, 60)
        self.assertEqual(service.capacity_per_slot, 4)
        self.assertIsNone(service.daily_capacity)

    def test_daily_capacity_must_be_positive(self):
        with self.assertRaises(ValidationError):
            DailyCapacityCreate(service_id=1, date=date.today(), capacity=0)

    def test_bulk_capacity_validates_weekdays(self):
        with self.assertRaises(ValidationError):
            DailyCapacityBulk(
                service_id=1,
                date_from=date.today(),
                date_to=date.today() + timedelta(days=3),
                capacity=4,
                days_of_week=[7],
            )

    def test_payment_type_is_limited_to_full_or_prepayment(self):
        self.assertEqual(PayIn(payment_type="full").payment_type, "full")
        self.assertEqual(PayIn(payment_type="prepayment").payment_type, "prepayment")
        with self.assertRaises(ValidationError):
            PayIn(payment_type="partial")

    def test_date_reservation_requires_a_valid_range(self):
        start = date.today() + timedelta(days=2)
        valid = ReservationCreate(service_id=1, pet_id=1,
                                  start_date=start, end_date=start + timedelta(days=1))
        self.assertEqual(valid.end_date - valid.start_date, timedelta(days=1))
        with self.assertRaises(ValidationError):
            ReservationCreate(service_id=1, pet_id=1,
                              start_date=start, end_date=start)

    def test_reservation_cannot_mix_slot_and_date_modes(self):
        with self.assertRaises(ValidationError):
            ReservationCreate(
                service_id=1, pet_id=1, slot_start="2030-01-01T10:00:00",
                start_date=date(2030, 1, 1), end_date=date(2030, 1, 2),
            )

    def test_model_has_date_based_columns_and_daily_capacity(self):
        self.assertIn("daily_capacity", Service.__table__.columns)
        self.assertTrue(Reservation.__table__.columns.slot_start.nullable)
        self.assertTrue(Reservation.__table__.columns.slot_end.nullable)
        self.assertIn("start_date", Reservation.__table__.columns)
        self.assertIn("end_date", Reservation.__table__.columns)
        self.assertIn("payment_type", Reservation.__table__.columns)
        self.assertEqual(Reservation.__table__.columns.payment_type.default.arg, "prepayment")
        self.assertTrue(Service.__table__.columns.duration_minutes.nullable)
        self.assertTrue(Service.__table__.columns.capacity_per_slot.nullable)
        self.assertIn("reserved_count", DailyCapacity.__table__.columns)


if __name__ == "__main__":
    unittest.main()
