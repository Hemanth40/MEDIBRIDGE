"""Phase 7: deliveries, assignments, throttled breadcrumbs, events, and OTP proof of delivery.

Revision ID: 0007_phase7_deliveries
Revises: 0006_phase6_fulfilment
Create Date: 2026-12-25 13:20:00+00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0007_phase7_deliveries"
down_revision: Union[str, Sequence[str], None] = "0006_phase6_fulfilment"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "deliveries",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("delivery_code", sa.String(length=32), nullable=False),
        sa.Column("fulfilment_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("delivery_partner_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("pickup_type", sa.String(length=16), nullable=False),
        sa.Column("pickup_location_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("handover_mode", sa.String(length=24), nullable=False),
        sa.Column("pickup_latitude", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("pickup_longitude", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("drop_latitude", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("drop_longitude", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("drop_label", sa.String(length=255), nullable=False),
        sa.Column("meet_landmark", sa.String(length=200), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("estimated_distance_m", sa.Integer(), nullable=True),
        sa.Column("estimated_duration_s", sa.Integer(), nullable=True),
        sa.Column("last_known_latitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("last_known_longitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("last_location_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("picked_up_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["delivery_partner_id"],
            ["delivery_partners.id"],
            name="fk_del_driver",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["fulfilment_id"],
            ["fulfilments.id"],
            name="fk_del_ful",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name="fk_del_order",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["pickup_location_id"],
            ["inventory_locations.id"],
            name="fk_del_pickup_loc",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_deliveries"),
        sa.UniqueConstraint("delivery_code", name="uq_deliveries_code"),
        sa.UniqueConstraint("fulfilment_id", name="uq_deliveries_fulfilment"),
    )
    op.create_index(
        "ix_del_driver_status", "deliveries", ["delivery_partner_id", "status"]
    )
    op.create_index("ix_del_order", "deliveries", ["order_id"])

    op.create_table(
        "delivery_assignments",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("delivery_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("delivery_partner_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("assigned_by_admin_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["assigned_by_admin_id"],
            ["users.id"],
            name="fk_del_assign_admin",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["delivery_id"],
            ["deliveries.id"],
            name="fk_del_assign_del",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["delivery_partner_id"],
            ["delivery_partners.id"],
            name="fk_del_assign_drv",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_delivery_assignments"),
    )
    op.create_index(
        "ix_del_assign_del_time", "delivery_assignments", ["delivery_id", "created_at"]
    )

    op.create_table(
        "delivery_locations",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("delivery_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("delivery_partner_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("latitude", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("longitude", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("heading", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("speed_mps", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("accuracy_m", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["delivery_id"],
            ["deliveries.id"],
            name="fk_del_loc_del",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["delivery_partner_id"],
            ["delivery_partners.id"],
            name="fk_del_loc_drv",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_delivery_locations"),
    )
    op.create_index(
        "ix_del_loc_del_time", "delivery_locations", ["delivery_id", "recorded_at"]
    )

    op.create_table(
        "delivery_events",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("delivery_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("latitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("longitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name="fk_del_ev_actor",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["delivery_id"],
            ["deliveries.id"],
            name="fk_del_ev_del",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_delivery_events"),
    )
    op.create_index(
        "ix_del_events_del_time", "delivery_events", ["delivery_id", "created_at"]
    )

    op.create_table(
        "proof_of_delivery",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("delivery_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("otp_hash", sa.String(length=255), nullable=False),
        sa.Column("otp_encrypted", sa.String(length=512), nullable=False),
        sa.Column("otp_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts_used", sa.Integer(), server_default="0", nullable=False),
        sa.Column("max_attempts", sa.Integer(), server_default="5", nullable=False),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verified_by_driver_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("signature_storage_key", sa.String(length=512), nullable=True),
        sa.Column("receiver_name", sa.String(length=120), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "attempts_used >= 0 AND max_attempts > 0",
            name="ck_pod_attempts_bounds",
        ),
        sa.ForeignKeyConstraint(
            ["delivery_id"],
            ["deliveries.id"],
            name="fk_pod_del",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["verified_by_driver_id"],
            ["delivery_partners.id"],
            name="fk_pod_drv",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_proof_of_delivery"),
        sa.UniqueConstraint("delivery_id", name="uq_pod_delivery"),
    )


def downgrade() -> None:
    op.drop_table("proof_of_delivery")
    op.drop_table("delivery_events")
    op.drop_table("delivery_locations")
    op.drop_table("delivery_assignments")
    op.drop_table("deliveries")
