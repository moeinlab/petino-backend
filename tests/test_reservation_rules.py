import os
import unittest
from datetime import datetime, time
from fastapi import HTTPException

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://petino:petino_pass@localhost:5432/petino",
)
os.environ.setdefault("JWT_SECRET", "test-secret-for-petino-unit-tests")

from app.models import WorkingHour
from app.utils.datetime import petino_weekday
from app.services.reservations import (
    calculate_payment_amount,
    validate_slot_in_working_hours,
    validate_cancellable_status,
)


class ReservationRuleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.working_hour = WorkingHour(
            center_id=1,
            day_of_week=0,
            open_time=time(9, 0),
            close_time=time(18, 0),
            is_closed=False,
        )

    def test_weekday_mapping_uses_saturday_as_zero_and_friday_as_six(self) -> None:
        self.assertEqual(petino_weekday(datetime(2026, 12, 5).date()), 0)
        self.assertEqual(petino_weekday(datetime(2026, 12, 4).date()), 6)

    def test_valid_generated_slot(self) -> None:
        end = validate_slot_in_working_hours(
            datetime(2030, 1, 1, 9, 30), 30, self.working_hour
        )
        self.assertEqual(end, datetime(2030, 1, 1, 10, 0))

    def test_off_grid_slot_is_rejected(self) -> None:
        with self.assertRaises(HTTPException):
            validate_slot_in_working_hours(
                datetime(2030, 1, 1, 9, 15), 30, self.working_hour
            )

    def test_slot_outside_working_hours_is_rejected(self) -> None:
        with self.assertRaises(HTTPException):
            validate_slot_in_working_hours(
                datetime(2030, 1, 1, 17, 45), 30, self.working_hour
            )

    def test_closed_day_rejects_slots(self) -> None:
        self.working_hour.is_closed = True
        with self.assertRaises(HTTPException):
            validate_slot_in_working_hours(
                datetime(2030, 1, 1, 9, 0), 30, self.working_hour
            )

    def test_full_payment_uses_total_price(self) -> None:
        self.assertEqual(calculate_payment_amount(500000, 100000, "full"), 500000)

    def test_prepayment_uses_configured_prepayment_amount(self) -> None:
        self.assertEqual(calculate_payment_amount(500000, 100000, "prepayment"), 100000)

    def test_unpaid_reservation_can_be_cancelled(self) -> None:
        validate_cancellable_status("pending_payment")

    def test_confirmed_reservation_cannot_be_cancelled(self) -> None:
        with self.assertRaises(HTTPException):
            validate_cancellable_status("confirmed")

    def test_cancelled_or_expired_reservation_cannot_be_cancelled_again(self) -> None:
        for status in ("cancelled", "expired", "completed", "refund_needed"):
            with self.subTest(status=status):
                with self.assertRaises(HTTPException):
                    validate_cancellable_status(status)



if __name__ == "__main__":
    unittest.main()
