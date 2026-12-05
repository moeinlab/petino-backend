import unittest
import os
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost/test")
os.environ.setdefault("JWT_SECRET", "test-secret-for-unit-tests-only")
from pydantic import ValidationError
from app.schemas.admin import (
    AdminUserCreate, AdminCenterCreate, AdminServiceCreate,
    AdminPetCreate, AdminUserPatch,
)
import ast
from pathlib import Path


class Phase21SchemaTests(unittest.TestCase):
    def test_center_admin_requires_center_type(self):
        with self.assertRaises(ValidationError):
            AdminUserCreate(full_name="Center Admin", username="centeradmin",
                            email="center@example.com", password="password123",
                            role="center_admin")

    def test_pet_owner_cannot_have_center_type(self):
        with self.assertRaises(ValidationError):
            AdminUserCreate(full_name="Pet Owner", username="petowner",
                            email="pet@example.com", password="password123",
                            role="pet_owner", center_type="vet")

    def test_service_duration_multiple_of_fifteen(self):
        with self.assertRaises(ValidationError):
            AdminServiceCreate(center_id=1, name="Checkup", description="General",
                               price=100, duration_minutes=20,
                               payment_methods=["online"])

    def test_user_patch_cannot_set_required_fields_to_null(self):
        with self.assertRaises(ValidationError):
            AdminUserPatch(full_name=None)

    def test_phase_21_routes_registered(self):
        source = (Path(__file__).parents[1] / "app/api/v1/router.py").read_text()
        tree = ast.parse(source)
        paths = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.AsyncFunctionDef):
                for decorator in node.decorator_list:
                    if isinstance(decorator, ast.Call) and decorator.args:
                        if isinstance(decorator.args[0], ast.Constant):
                            paths.add(decorator.args[0].value)
        expected = {
            "/admin/centers", "/admin/centers/{center_id}/suspend",
            "/admin/services", "/admin/users/{user_id}/reset-password",
            "/admin/pets", "/admin/reservations",
            "/center-admin/reservations/{reservation_id}",
        }
        self.assertTrue(expected.issubset(paths))


if __name__ == "__main__":
    unittest.main()
