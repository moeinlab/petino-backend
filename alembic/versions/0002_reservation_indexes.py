"""Add reservation lookup indexes required by Phase 1."""

from alembic import op

revision = "0002_reservation_indexes"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_reservations_user_id "
        "ON reservations (user_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_reservations_center_id "
        "ON reservations (center_id)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_reservations_user_id")
    op.execute("DROP INDEX IF EXISTS ix_reservations_center_id")
