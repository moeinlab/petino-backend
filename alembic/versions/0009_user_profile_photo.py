"""Add profile photo URL to users."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0009_user_profile_photo"
down_revision = "0008_restore_prepayment_default"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = {column["name"] for column in inspect(op.get_bind()).get_columns("users")}
    if "photo_url" not in columns:
        op.add_column("users", sa.Column("photo_url", sa.String(length=500), nullable=True))


def downgrade() -> None:
    columns = {column["name"] for column in inspect(op.get_bind()).get_columns("users")}
    if "photo_url" in columns:
        op.drop_column("users", "photo_url")
