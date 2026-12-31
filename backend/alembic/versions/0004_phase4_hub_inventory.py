"""Phase 4: medicine batches, inventory locations, hub inventory, movements, reservations.

Revision ID: 0004_phase4_hub_inventory
Revises: 0003_phase3_prescriptions
Create Date: 2026-12-25 07:15:00+00:00
"""

from typing import Sequence, Union
import uuid

from alembic import op
import sqlalchemy as sa

revision: str = "0004_phase4_hub_inventory"
down_revision: Union[str, Sequence[str], None] = "0003_phase3_prescriptions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "medicine_batches",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("medicine_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("batch_number", sa.String(length=80), nullable=False),
        sa.Column("manufactured_date", sa.Date(), nullable=True),
        sa.Column("expiry_date", sa.Date(), nullable=False),
        sa.Column("is_recalled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["medicine_id"], ["medicines.id"], name="fk_medicine_batches_medicine_id_medicines", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_medicine_batches"),
        sa.UniqueConstraint("medicine_id", "batch_number", name="uq_med_batches_med_batch"),
    )
    op.create_index("ix_med_batches_med_expiry", "medicine_batches", ["medicine_id", "expiry_date"])

    op.create_table(
        "inventory_locations",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("location_type", sa.String(length=16), nullable=False),
        sa.Column("partner_pharmacy_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("latitude", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("longitude", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "(location_type = 'HUB' AND partner_pharmacy_id IS NULL) OR (location_type = 'PARTNER' AND partner_pharmacy_id IS NOT NULL)",
            name="ck_inv_locations_type_partner",
        ),
        sa.ForeignKeyConstraint(["partner_pharmacy_id"], ["partner_pharmacies.id"], name="fk_inv_loc_partner_pharmacy", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_inventory_locations"),
        sa.UniqueConstraint("code", name="uq_inventory_locations_code"),
        sa.UniqueConstraint("partner_pharmacy_id", name="uq_inventory_locations_partner_pharmacy_id"),
    )

    op.create_table(
        "hub_inventory",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("location_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("medicine_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("batch_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("total_quantity", sa.Integer(), nullable=False),
        sa.Column("reserved_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "available_quantity",
            sa.Integer(),
            sa.Computed("total_quantity - reserved_quantity", persisted=True),
            nullable=False,
        ),
        sa.Column("reorder_threshold", sa.Integer(), nullable=False, server_default="20"),
        sa.Column("unit_cost", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "total_quantity >= 0 AND reserved_quantity >= 0 AND reserved_quantity <= total_quantity",
            name="ck_hub_inv_qty_bounds",
        ),
        sa.ForeignKeyConstraint(["batch_id"], ["medicine_batches.id"], name="fk_hub_inventory_batch_id_medicine_batches", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["location_id"], ["inventory_locations.id"], name="fk_hub_inventory_location_id_inventory_locations", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["medicine_id"], ["medicines.id"], name="fk_hub_inventory_medicine_id_medicines", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_hub_inventory"),
        sa.UniqueConstraint("location_id", "medicine_id", "batch_id", name="uq_hub_inv_loc_med_batch"),
    )
    op.create_index("ix_hub_inv_med", "hub_inventory", ["medicine_id"])

    op.create_table(
        "inventory_movements",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("source_type", sa.String(length=16), nullable=False),
        sa.Column("inventory_location_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("medicine_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("batch_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("movement_type", sa.String(length=24), nullable=False),
        sa.Column("quantity_delta", sa.Integer(), nullable=False),
        sa.Column("reserved_delta", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("balance_total_after", sa.Integer(), nullable=False),
        sa.Column("balance_reserved_after", sa.Integer(), nullable=False),
        sa.Column("reference_type", sa.String(length=40), nullable=True),
        sa.Column("reference_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("actor_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], name="fk_inv_mov_actor", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["batch_id"], ["medicine_batches.id"], name="fk_inv_mov_batch", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["inventory_location_id"], ["inventory_locations.id"], name="fk_inv_mov_loc", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["medicine_id"], ["medicines.id"], name="fk_inv_mov_med", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_inventory_movements"),
    )
    op.create_index("ix_inv_mov_med_time", "inventory_movements", ["medicine_id", "created_at"])
    op.create_index("ix_inv_mov_ref", "inventory_movements", ["reference_type", "reference_id"])

    op.create_table(
        "inventory_reservations",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("source_type", sa.String(length=16), nullable=False),
        sa.Column("hub_inventory_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("partner_inventory_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("batch_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("order_item_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("fulfilment_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="ACTIVE"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_inv_res_qty_positive"),
        sa.ForeignKeyConstraint(["batch_id"], ["medicine_batches.id"], name="fk_inv_res_batch", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["hub_inventory_id"], ["hub_inventory.id"], name="fk_inv_res_hub_inv", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], name="fk_inv_res_order", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["order_item_id"], ["order_items.id"], name="fk_inv_res_order_item", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_inventory_reservations"),
    )
    op.create_index("ix_inv_res_order_status", "inventory_reservations", ["order_id", "status"])

    # Seed the primary Central Hub location cleanly
    loc_table = sa.table(
        "inventory_locations",
        sa.column("id", sa.Uuid(as_uuid=True)),
        sa.column("location_type", sa.String()),
        sa.column("partner_pharmacy_id", sa.Uuid(as_uuid=True)),
        sa.column("code", sa.String()),
        sa.column("name", sa.String()),
        sa.column("address", sa.Text()),
        sa.column("latitude", sa.Numeric()),
        sa.column("longitude", sa.Numeric()),
        sa.column("is_active", sa.Boolean()),
    )
    op.bulk_insert(
        loc_table,
        [
            {
                "id": uuid.UUID("22222222-2222-4222-8222-222222222201"),
                "location_type": "HUB",
                "partner_pharmacy_id": None,
                "code": "HUB-BLR-01",
                "name": "MediBridge Central Hub Bengaluru",
                "address": "100 Feet Road, Indiranagar, Bengaluru, Karnataka 560038",
                "latitude": 12.978369,
                "longitude": 77.640836,
                "is_active": True,
            }
        ],
    )


def downgrade() -> None:
    op.drop_table("inventory_reservations")
    op.drop_table("inventory_movements")
    op.drop_table("hub_inventory")
    op.drop_table("inventory_locations")
    op.drop_table("medicine_batches")
