"""Phase 2: medicine categories, catalogue, ingredients, images, carts, and orders.

Revision ID: 0002_phase2_catalogue_orders
Revises: 0001_phase1_foundation
Create Date: 2026-12-25 06:45:00+00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_phase2_catalogue_orders"
down_revision: Union[str, Sequence[str], None] = "0001_phase1_foundation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "categories",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("icon_name", sa.String(length=64), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_categories"),
        sa.UniqueConstraint("name", name="uq_categories_name"),
        sa.UniqueConstraint("slug", name="uq_categories_slug"),
    )
    op.create_index("ix_categories_active_sort", "categories", ["is_active", "sort_order"])

    op.create_table(
        "medicines",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("category_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("sku", sa.String(length=64), nullable=False),
        sa.Column("brand_name", sa.String(length=180), nullable=False),
        sa.Column("generic_name", sa.String(length=180), nullable=False),
        sa.Column("strength", sa.String(length=64), nullable=False),
        sa.Column("dosage_form", sa.String(length=64), nullable=False),
        sa.Column("pack_size", sa.String(length=64), nullable=False),
        sa.Column("manufacturer", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("storage_instructions", sa.String(length=255), nullable=True),
        sa.Column("mrp", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("selling_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("rx_required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("schedule_class", sa.String(length=16), nullable=False, server_default="OTC"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("mrp >= 0 AND selling_price >= 0 AND selling_price <= mrp", name="ck_medicines_price_bounds"),
        sa.ForeignKeyConstraint(["category_id"], ["categories.id"], name="fk_medicines_category_id_categories", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_medicines"),
        sa.UniqueConstraint("sku", name="uq_medicines_sku"),
    )
    op.create_index("ix_medicines_brand", "medicines", ["brand_name"])
    op.create_index("ix_medicines_generic", "medicines", ["generic_name"])
    op.create_index("ix_medicines_form_strength", "medicines", ["dosage_form", "strength"])
    op.create_index("ix_medicines_category_active", "medicines", ["category_id", "is_active"])

    op.create_table(
        "medicine_ingredients",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("medicine_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("ingredient_name", sa.String(length=160), nullable=False),
        sa.Column("strength_value", sa.String(length=64), nullable=False),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.ForeignKeyConstraint(["medicine_id"], ["medicines.id"], name="fk_medicine_ingredients_medicine_id_medicines", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_medicine_ingredients"),
    )
    op.create_index("ix_medicine_ingredients_med", "medicine_ingredients", ["medicine_id"])
    op.create_index("ix_medicine_ingredients_name", "medicine_ingredients", ["ingredient_name"])

    op.create_table(
        "medicine_images",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("medicine_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("image_url", sa.Text(), nullable=False),
        sa.Column("alt_text", sa.String(length=160), nullable=True),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(["medicine_id"], ["medicines.id"], name="fk_medicine_images_medicine_id_medicines", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_medicine_images"),
    )
    op.create_index("ix_medicine_images_med", "medicine_images", ["medicine_id"])

    op.create_table(
        "carts",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["customer_id"], ["customer_profiles.id"], name="fk_carts_customer_id_customer_profiles", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_carts"),
        sa.UniqueConstraint("customer_id", name="uq_carts_customer_id"),
    )

    op.create_table(
        "cart_items",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("cart_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("medicine_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_cart_items_qty_positive"),
        sa.ForeignKeyConstraint(["cart_id"], ["carts.id"], name="fk_cart_items_cart_id_carts", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["medicine_id"], ["medicines.id"], name="fk_cart_items_medicine_id_medicines", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_cart_items"),
        sa.UniqueConstraint("cart_id", "medicine_id", name="uq_cart_items_cart_medicine"),
    )

    op.create_table(
        "orders",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("order_number", sa.String(length=32), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("delivery_address_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("prescription_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("handover_mode", sa.String(length=24), nullable=False),
        sa.Column("meet_latitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("meet_longitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("meet_landmark", sa.String(length=200), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("requires_prescription", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("payment_method", sa.String(length=24), nullable=False),
        sa.Column("payment_status", sa.String(length=24), nullable=False, server_default="PENDING"),
        sa.Column("subtotal_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("delivery_fee", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
        sa.Column("discount_amount", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
        sa.Column("total_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("cancellation_reason", sa.Text(), nullable=True),
        sa.Column("cancelled_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "subtotal_amount >= 0 AND delivery_fee >= 0 AND discount_amount >= 0 AND total_amount >= 0",
            name="ck_orders_amounts_non_negative",
        ),
        sa.ForeignKeyConstraint(["cancelled_by"], ["users.id"], name="fk_orders_cancelled_by_users", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["customer_id"], ["customer_profiles.id"], name="fk_orders_customer_id_customer_profiles", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["delivery_address_id"], ["customer_addresses.id"], name="fk_orders_delivery_address_id_customer_addresses", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_orders"),
        sa.UniqueConstraint("order_number", name="uq_orders_order_number"),
    )
    op.create_index("ix_orders_customer_created", "orders", ["customer_id", "created_at"])
    op.create_index("ix_orders_status_created", "orders", ["status", "created_at"])

    op.create_table(
        "order_items",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("medicine_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("medicine_name_snapshot", sa.String(length=200), nullable=False),
        sa.Column("strength_snapshot", sa.String(length=64), nullable=False),
        sa.Column("dosage_form_snapshot", sa.String(length=64), nullable=False),
        sa.Column("rx_required_snapshot", sa.Boolean(), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("line_total", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.CheckConstraint("quantity > 0 AND unit_price >= 0 AND line_total >= 0", name="ck_order_items_positive"),
        sa.ForeignKeyConstraint(["medicine_id"], ["medicines.id"], name="fk_order_items_medicine_id_medicines", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], name="fk_order_items_order_id_orders", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_order_items"),
    )
    op.create_index("ix_order_items_order", "order_items", ["order_id"])


def downgrade() -> None:
    op.drop_table("order_items")
    op.drop_table("orders")
    op.drop_table("cart_items")
    op.drop_table("carts")
    op.drop_table("medicine_images")
    op.drop_table("medicine_ingredients")
    op.drop_table("medicines")
    op.drop_table("categories")
