"""Add boarding/daycare date reservations and daily capacity."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0004_phase2_2_1_boarding_daycare"
down_revision = "0003_phase2_1_admin"
branch_labels = None
depends_on = None

def _columns(table):
    return {c["name"] for c in inspect(op.get_bind()).get_columns(table)}

def upgrade():
    if "daily_capacity" not in _columns("services"):
        op.add_column("services", sa.Column("daily_capacity", sa.Integer(), nullable=True))
    if "start_date" not in _columns("reservations"):
        op.add_column("reservations", sa.Column("start_date", sa.Date(), nullable=True))
    if "end_date" not in _columns("reservations"):
        op.add_column("reservations", sa.Column("end_date", sa.Date(), nullable=True))
    reservation_columns = _columns("reservations")
    if "slot_start" in reservation_columns:
        op.alter_column("reservations", "slot_start", existing_type=sa.DateTime(), nullable=True)
    if "slot_end" in reservation_columns:
        op.alter_column("reservations", "slot_end", existing_type=sa.DateTime(), nullable=True)
    tables = set(inspect(op.get_bind()).get_table_names())
    if "daily_capacities" not in tables:
        op.create_table(
            "daily_capacities",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("service_id", sa.Integer(), sa.ForeignKey("services.id", ondelete="CASCADE"), nullable=False),
            sa.Column("date", sa.Date(), nullable=False),
            sa.Column("capacity", sa.Integer(), nullable=False),
            sa.Column("reserved_count", sa.Integer(), nullable=False, server_default="0"),
            sa.UniqueConstraint("service_id", "date", name="uq_daily_capacities_service_date"),
        )
        op.create_index("ix_daily_capacities_service_date", "daily_capacities", ["service_id", "date"])
        op.create_index("ix_daily_capacities_service_id", "daily_capacities", ["service_id"])

def downgrade():
    tables = set(inspect(op.get_bind()).get_table_names())
    if "daily_capacities" in tables:
        op.drop_table("daily_capacities")
    if "start_date" in _columns("reservations"):
        op.drop_column("reservations", "start_date")
    if "end_date" in _columns("reservations"):
        op.drop_column("reservations", "end_date")
    if "daily_capacity" in _columns("services"):
        op.drop_column("services", "daily_capacity")
    # Existing slot values remain compatible; nullability is intentionally not narrowed.
