"""Phase 3: prescriptions, extractions, extracted items, and pharmacist reviews.

Revision ID: 0003_phase3_prescriptions
Revises: 0002_phase2_catalogue_orders
Create Date: 2026-12-25 07:05:00+00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_phase3_prescriptions"
down_revision: Union[str, Sequence[str], None] = "0002_phase2_catalogue_orders"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "prescriptions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("file_storage_key", sa.String(length=512), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="UPLOADED"),
        sa.Column("replaced_from_prescription_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("customer_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["customer_id"], ["customer_profiles.id"], name="fk_prescriptions_customer_id_customer_profiles", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["replaced_from_prescription_id"], ["prescriptions.id"], name="fk_prescriptions_replaced_from_prescription_id_prescriptions", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_prescriptions"),
    )
    op.create_index("ix_prescriptions_customer_created", "prescriptions", ["customer_id", "created_at"])
    op.create_index("ix_prescriptions_status_created", "prescriptions", ["status", "created_at"])

    op.create_table(
        "prescription_extractions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("prescription_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("engine", sa.String(length=24), nullable=False),
        sa.Column("model_name", sa.String(length=80), nullable=True),
        sa.Column("doctor_name", sa.String(length=160), nullable=True),
        sa.Column("doctor_registration_no", sa.String(length=80), nullable=True),
        sa.Column("clinic_name", sa.String(length=180), nullable=True),
        sa.Column("patient_name", sa.String(length=160), nullable=True),
        sa.Column("prescribed_date", sa.Date(), nullable=True),
        sa.Column("overall_confidence", sa.Numeric(precision=4, scale=3), nullable=True),
        sa.Column("warnings_json", sa.JSON(), nullable=False),
        sa.Column("raw_response_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["prescription_id"], ["prescriptions.id"], name="fk_prescription_extractions_prescription_id_prescriptions", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_prescription_extractions"),
    )
    op.create_index("ix_rx_extractions_rx_created", "prescription_extractions", ["prescription_id", "created_at"])

    op.create_table(
        "prescription_items",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("extraction_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("prescription_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("raw_line", sa.Text(), nullable=True),
        sa.Column("extracted_medicine_name", sa.String(length=200), nullable=True),
        sa.Column("extracted_strength", sa.String(length=64), nullable=True),
        sa.Column("extracted_dosage_form", sa.String(length=64), nullable=True),
        sa.Column("dosage", sa.String(length=80), nullable=True),
        sa.Column("frequency", sa.String(length=80), nullable=True),
        sa.Column("duration", sa.String(length=80), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=True),
        sa.Column("confidence", sa.Numeric(precision=4, scale=3), nullable=True),
        sa.Column("matched_medicine_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("match_score", sa.Numeric(precision=4, scale=3), nullable=True),
        sa.Column("pharmacist_medicine_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("pharmacist_corrected_name", sa.String(length=200), nullable=True),
        sa.Column("pharmacist_corrected_strength", sa.String(length=64), nullable=True),
        sa.Column("pharmacist_corrected_quantity", sa.Integer(), nullable=True),
        sa.Column("is_confirmed_by_pharmacist", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.ForeignKeyConstraint(["extraction_id"], ["prescription_extractions.id"], name="fk_prescription_items_extraction_id_prescription_extractions", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["matched_medicine_id"], ["medicines.id"], name="fk_prescription_items_matched_medicine_id_medicines", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["pharmacist_medicine_id"], ["medicines.id"], name="fk_prescription_items_pharmacist_medicine_id_medicines", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["prescription_id"], ["prescriptions.id"], name="fk_prescription_items_prescription_id_prescriptions", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_prescription_items"),
    )
    op.create_index("ix_rx_items_rx", "prescription_items", ["prescription_id"])

    op.create_table(
        "prescription_reviews",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("prescription_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("pharmacist_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("remarks", sa.Text(), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["pharmacist_id"], ["pharmacist_profiles.id"], name="fk_prescription_reviews_pharmacist_id_pharmacist_profiles", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["prescription_id"], ["prescriptions.id"], name="fk_prescription_reviews_prescription_id_prescriptions", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_prescription_reviews"),
    )
    op.create_index("ix_rx_reviews_rx_time", "prescription_reviews", ["prescription_id", "reviewed_at"])

    op.create_foreign_key(
        "fk_orders_prescription_id_prescriptions",
        "orders",
        "prescriptions",
        ["prescription_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_orders_prescription_id_prescriptions", "orders", type_="foreignkey")
    op.drop_table("prescription_reviews")
    op.drop_table("prescription_items")
    op.drop_table("prescription_extractions")
    op.drop_table("prescriptions")
