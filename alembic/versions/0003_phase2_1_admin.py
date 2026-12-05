"""Add Phase 2.1 admin panel fields.

Revision ID: 0003_phase2_1_admin
Revises: 0002_reservation_indexes
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0003_phase2_1_admin"
down_revision = "0002_reservation_indexes"
branch_labels = None
depends_on = None


def _columns(table_name: str) -> set[str]:
    return {column["name"] for column in inspect(op.get_bind()).get_columns(table_name)}


def upgrade() -> None:
    if "phone" not in _columns("users"):
        op.add_column("users", sa.Column("phone", sa.String(length=20), nullable=True))
    if "is_deleted" not in _columns("pets"):
        op.add_column(
            "pets",
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
        op.alter_column("pets", "is_deleted", server_default=None)


def downgrade() -> None:
    if "is_deleted" in _columns("pets"):
        op.drop_column("pets", "is_deleted")
    if "phone" in _columns("users"):
        op.drop_column("users", "phone")
