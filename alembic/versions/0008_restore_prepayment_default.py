"""Restore prepayment as the default reservation payment type."""

from alembic import op
import sqlalchemy as sa

revision = "0008_restore_prepayment_default"
down_revision = "0007_full_payment_default"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "reservations",
        "payment_type",
        existing_type=sa.String(length=20),
        existing_nullable=False,
        existing_server_default="full",
        server_default="prepayment",
    )


def downgrade() -> None:
    op.alter_column(
        "reservations",
        "payment_type",
        existing_type=sa.String(length=20),
        existing_nullable=False,
        existing_server_default="prepayment",
        server_default="full",
    )
