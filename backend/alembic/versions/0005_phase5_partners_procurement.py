"""Phase 5: partner inventory, fulfilment packages, and procurement workflow.

Revision ID: 0005_phase5_partners_proc
Revises: 0004_phase4_hub_inventory
Create Date: 2026-12-25 07:25:00+00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0005_phase5_partners_proc"
down_revision: Union[str, Sequence[str], None] = "0004_phase4_hub_inventory"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "partner_inventory",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("partner_pharmacy_id", sa.Uuid(as_uuid=True), nullable=False),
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
        sa.Column("partner_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("is_available", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "total_quantity >= 0 AND reserved_quantity >= 0 AND reserved_quantity <= total_quantity AND partner_price >= 0",
            name="ck_partner_inv_bounds",
        ),
        sa.ForeignKeyConstraint(["batch_id"], ["medicine_batches.id"], name="fk_pinv_batch", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["location_id"], ["inventory_locations.id"], name="fk_pinv_loc", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["medicine_id"], ["medicines.id"], name="fk_pinv_med", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["partner_pharmacy_id"], ["partner_pharmacies.id"], name="fk_pinv_partner", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_partner_inventory"),
        sa.UniqueConstraint("partner_pharmacy_id", "medicine_id", "batch_id", name="uq_partner_inv_partner_med_batch"),
    )
    op.create_index("ix_partner_inv_med_avail", "partner_inventory", ["medicine_id", "is_available"])

    op.create_table(
        "fulfilments",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("package_code", sa.String(length=40), nullable=False),
        sa.Column("order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("source_type", sa.String(length=16), nullable=False),
        sa.Column("inventory_location_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("partner_pharmacy_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(length=36), nullable=False),
        sa.Column("package_subtotal", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
        sa.Column("authorized_delivery_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["inventory_location_id"], ["inventory_locations.id"], name="fk_ful_inv_loc", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], name="fk_ful_order", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["partner_pharmacy_id"], ["partner_pharmacies.id"], name="fk_ful_partner", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_fulfilments"),
        sa.UniqueConstraint("package_code", name="uq_fulfilments_package_code"),
    )
    op.create_index("ix_fulfilments_order", "fulfilments", ["order_id"])
    op.create_index("ix_fulfilments_partner_status", "fulfilments", ["partner_pharmacy_id", "status"])

    op.create_table(
        "fulfilment_items",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("fulfilment_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("order_item_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("medicine_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("batch_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_ful_items_qty_pos"),
        sa.ForeignKeyConstraint(["batch_id"], ["medicine_batches.id"], name="fk_ful_item_batch", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["fulfilment_id"], ["fulfilments.id"], name="fk_ful_item_ful", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["medicine_id"], ["medicines.id"], name="fk_ful_item_med", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["order_item_id"], ["order_items.id"], name="fk_ful_item_oi", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_fulfilment_items"),
    )

    op.create_table(
        "procurement_requests",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("request_code", sa.String(length=32), nullable=False),
        sa.Column("fulfilment_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("partner_pharmacy_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("requested_by_admin_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("partner_remarks", sa.Text(), nullable=True),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["fulfilment_id"], ["fulfilments.id"], name="fk_proc_req_ful", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], name="fk_proc_req_order", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["partner_pharmacy_id"], ["partner_pharmacies.id"], name="fk_proc_req_partner", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["requested_by_admin_id"], ["users.id"], name="fk_proc_req_admin", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_procurement_requests"),
        sa.UniqueConstraint("fulfilment_id", name="uq_proc_req_fulfilment"),
        sa.UniqueConstraint("request_code", name="uq_proc_req_code"),
    )
    op.create_index("ix_proc_req_partner_status", "procurement_requests", ["partner_pharmacy_id", "status"])

    op.create_table(
        "procurement_items",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("procurement_request_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("order_item_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("medicine_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("requested_qty", sa.Integer(), nullable=False),
        sa.Column("confirmed_qty", sa.Integer(), nullable=True),
        sa.Column("confirmed_unit_price", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("batch_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.CheckConstraint("requested_qty > 0", name="ck_proc_items_req_qty_pos"),
        sa.ForeignKeyConstraint(["batch_id"], ["medicine_batches.id"], name="fk_proc_item_batch", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["medicine_id"], ["medicines.id"], name="fk_proc_item_med", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["order_item_id"], ["order_items.id"], name="fk_proc_item_oi", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["procurement_request_id"], ["procurement_requests.id"], name="fk_proc_item_req", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_procurement_items"),
    )

    op.create_table(
        "procurement_events",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("procurement_request_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], name="fk_proc_ev_actor", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["procurement_request_id"], ["procurement_requests.id"], name="fk_proc_ev_req", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_procurement_events"),
    )
    op.create_index("ix_proc_events_req_time", "procurement_events", ["procurement_request_id", "created_at"])

    op.create_foreign_key(
        "fk_inv_res_partner_inv",
        "inventory_reservations",
        "partner_inventory",
        ["partner_inventory_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_inv_res_ful",
        "inventory_reservations",
        "fulfilments",
        ["fulfilment_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_inv_res_ful", "inventory_reservations", type_="foreignkey")
    op.drop_constraint("fk_inv_res_partner_inv", "inventory_reservations", type_="foreignkey")
    op.drop_table("procurement_events")
    op.drop_table("procurement_items")
    op.drop_table("procurement_requests")
    op.drop_table("fulfilment_items")
    op.drop_table("fulfilments")
    op.drop_table("partner_inventory")
