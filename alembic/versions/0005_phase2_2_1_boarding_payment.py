"""Add reservation payment type and nullable boarding service fields."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0005_phase2_2_1_boarding_payment"
down_revision = "0004_phase2_2_1_boarding_daycare"
branch_labels = None
depends_on = None


def _columns(table_name: str) -> set[str]:
    return {column["name"] for column in inspect(op.get_bind()).get_columns(table_name)}


def _check_constraints(table_name: str) -> set[str]:
    return {
        constraint.get("name")
        for constraint in inspect(op.get_bind()).get_check_constraints(table_name)
    }


def upgrade() -> None:
    service_columns = _columns("services")

    # Boarding services do not use hourly duration or per-slot capacity.
    if "duration_minutes" in service_columns:
        op.alter_column(
            "services",
            "duration_minutes",
            existing_type=sa.Integer(),
            nullable=True,
        )

    if "capacity_per_slot" in service_columns:
        op.alter_column(
            "services",
            "capacity_per_slot",
            existing_type=sa.Integer(),
            nullable=True,
        )

    reservation_columns = _columns("reservations")

    # Existing reservations receive the default payment choice.
    if "payment_type" not in reservation_columns:
        op.add_column(
            "reservations",
            sa.Column(
                "payment_type",
                sa.String(length=20),
                nullable=False,
                server_default="prepayment",
            ),
        )

    if "ck_reservations_payment_type" not in _check_constraints("reservations"):
        op.create_check_constraint(
            "ck_reservations_payment_type",
            "reservations",
            "payment_type IN ('full', 'prepayment')",
        )


def downgrade() -> None:
    if "ck_reservations_payment_type" in _check_constraints("reservations"):
        op.drop_constraint(
            "ck_reservations_payment_type",
            "reservations",
            type_="check",
        )

    if "payment_type" in _columns("reservations"):
        op.drop_column("reservations", "payment_type")

    # Do not force duration/capacity back to NOT NULL: boarding rows may
    # legitimately contain NULL values after this migration.
