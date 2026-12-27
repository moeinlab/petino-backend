"""Add service photos."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0006_service_photos"
down_revision = "0005_phase2_2_1_boarding_payment"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = {column["name"] for column in inspect(op.get_bind()).get_columns("services")}
    if "photo_url" not in columns:
        op.add_column(
            "services",
            sa.Column("photo_url", sa.String(length=500), nullable=True),
        )


def downgrade() -> None:
    columns = {column["name"] for column in inspect(op.get_bind()).get_columns("services")}
    if "photo_url" in columns:
        op.drop_column("services", "photo_url")
