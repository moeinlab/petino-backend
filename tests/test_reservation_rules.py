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
    calculate_refund,
    calculate_payment_amount,
    validate_slot_in_working_hours,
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

    def test_pending_payment_has_no_refund(self) -> None:
        refund = calculate_refund(
            "pending_payment",
            200000,
            datetime(2030, 1, 2, 9, 0),
            datetime(2030, 1, 1, 9, 0),
        )
        self.assertEqual(refund, (0, 0))

    def test_full_payment_refund_is_based_on_the_full_paid_amount(self) -> None:
        refund = calculate_refund(
            "confirmed", 500000,
            datetime(2030, 1, 2, 9, 0), datetime(2030, 1, 1, 9, 0),
        )
        self.assertEqual(refund, (400000, 80))

    def test_confirmed_reservation_refund_is_eighty_percent_at_24_hours(self) -> None:
        refund = calculate_refund(
            "confirmed",
            200000,
            datetime(2030, 1, 2, 9, 0),
            datetime(2030, 1, 1, 9, 0),
        )
        self.assertEqual(refund, (160000, 80))

    def test_confirmed_reservation_refund_is_forty_percent_under_24_hours(self) -> None:
        refund = calculate_refund(
            "confirmed",
            200000,
            datetime(2030, 1, 2, 8, 59),
            datetime(2030, 1, 1, 9, 0),
        )
        self.assertEqual(refund, (80000, 40))

    def test_cannot_cancel_after_service_start(self) -> None:
        with self.assertRaises(HTTPException):
            calculate_refund(
                "confirmed",
                200000,
                datetime(2030, 1, 1, 8, 59),
                datetime(2030, 1, 1, 9, 0),
            )


if __name__ == "__main__":
    unittest.main()
