import unittest
from datetime import date, timedelta
from pydantic import ValidationError

from app.schemas.auth import RegisterIn
from app.schemas.center import CenterPatch, ServiceCreate, ServicePatch, WorkingHoursReplace
from app.schemas.pet import PetCreate, PetPatch


class SchemaValidationTests(unittest.TestCase):
    def test_center_admin_must_supply_center_type(self) -> None:
        with self.assertRaises(ValidationError):
            RegisterIn(
                full_name="Center Admin",
                username="center_admin",
                email="center@example.com",
                password="password123",
                role="center_admin",
            )

    def test_pet_owner_cannot_supply_center_type(self) -> None:
        with self.assertRaises(ValidationError):
            RegisterIn(
                full_name="Pet Owner",
                username="pet_owner",
                email="owner@example.com",
                password="password123",
                role="pet_owner",
                center_type="vet",
            )

    def test_service_duration_must_be_multiple_of_fifteen(self) -> None:
        with self.assertRaises(ValidationError):
            ServiceCreate(
                name="Checkup",
                description="General checkup",
                price=100000,
                duration_minutes=20,
                payment_methods=["online"],
            )

    def test_working_hours_must_cover_seven_unique_days(self) -> None:
        with self.assertRaises(ValidationError):
            WorkingHoursReplace(items=[
                {
                    "day_of_week": 0,
                    "open_time": "09:00",
                    "close_time": "18:00",
                    "is_closed": False,
                }
            ] * 7)

    def test_patch_rejects_null_for_non_nullable_fields(self) -> None:
        with self.assertRaises(ValidationError):
            PetPatch(species=None)
        with self.assertRaises(ValidationError):
            CenterPatch(city=None)
        with self.assertRaises(ValidationError):
            ServicePatch(price=None)

    def test_pet_birth_date_must_be_in_the_past_on_create_and_patch(self) -> None:
        today = date.today()
        with self.assertRaises(ValidationError):
            PetCreate(
                name="Pet",
                species="dog",
                gender="male",
                birth_date=today,
            )
        with self.assertRaises(ValidationError):
            PetPatch(birth_date=today + timedelta(days=1))


if __name__ == "__main__":
    unittest.main()
