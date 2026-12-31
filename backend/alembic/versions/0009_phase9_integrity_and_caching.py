"""Phase 9: session active_role tracking, per-location batches, and persisted route geometry.

Revision ID: 0009_phase9_integrity_caching
Revises: 0008_phase8_payments_notifs
Create Date: 2026-12-25 17:35:00+00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0009_phase9_integrity_caching"
down_revision: Union[str, Sequence[str], None] = "0008_phase8_payments_notifs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "auth_sessions",
        sa.Column("active_role", sa.String(length=32), nullable=True),
    )

    op.add_column(
        "medicine_batches",
        sa.Column("owner_location_id", sa.Uuid(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_med_batches_location",
        "medicine_batches",
        "inventory_locations",
        ["owner_location_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.drop_constraint("uq_med_batches_med_batch", "medicine_batches", type_="unique")
    op.create_unique_constraint(
        "uq_med_batches_med_batch_loc",
        "medicine_batches",
        ["medicine_id", "batch_number", "owner_location_id"],
    )

    op.add_column(
        "deliveries",
        sa.Column("route_source", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "deliveries",
        sa.Column("route_geometry_json", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("deliveries", "route_geometry_json")
    op.drop_column("deliveries", "route_source")

    op.drop_constraint("uq_med_batches_med_batch_loc", "medicine_batches", type_="unique")
    op.create_unique_constraint(
        "uq_med_batches_med_batch",
        "medicine_batches",
        ["medicine_id", "batch_number"],
    )
    op.drop_constraint("fk_med_batches_location", "medicine_batches", type_="foreignkey")
    op.drop_column("medicine_batches", "owner_location_id")

    op.drop_column("auth_sessions", "active_role")
