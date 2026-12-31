"""Phase 8: payments, transactions, refunds, partner settlements, and notifications.

Revision ID: 0008_phase8_payments_notifs
Revises: 0007_phase7_deliveries
Create Date: 2026-12-25 13:40:00+00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0008_phase8_payments_notifs"
down_revision: Union[str, Sequence[str], None] = "0007_phase7_deliveries"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "payments",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("method", sa.String(length=24), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=3), server_default="INR", nullable=False),
        sa.Column("status", sa.String(length=24), server_default="PENDING", nullable=False),
        sa.Column("gateway_order_ref", sa.String(length=128), nullable=True),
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
        sa.CheckConstraint("amount >= 0", name="ck_pay_amount_non_neg"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], name="fk_pay_order", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_payments"),
        sa.UniqueConstraint("idempotency_key", name="uq_payments_idempotency"),
    )
    op.create_index("ix_pay_order", "payments", ["order_id"])

    op.create_table(
        "payment_transactions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("payment_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("external_event_id", sa.String(length=128), nullable=True),
        sa.Column("tx_type", sa.String(length=24), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column(
            "signature_verified",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column("raw_payload_json", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["payment_id"], ["payments.id"], name="fk_pay_tx_pay", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_payment_transactions"),
        sa.UniqueConstraint("external_event_id", name="uq_pay_tx_ext_event"),
    )
    op.create_index("ix_pay_tx_pay_time", "payment_transactions", ["payment_id", "created_at"])

    op.create_table(
        "refunds",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("payment_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=24), server_default="PENDING", nullable=False),
        sa.Column("initiated_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("external_refund_ref", sa.String(length=128), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("amount >= 0", name="ck_refund_amount_non_neg"),
        sa.ForeignKeyConstraint(["initiated_by"], ["users.id"], name="fk_ref_admin", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], name="fk_ref_order", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["payment_id"], ["payments.id"], name="fk_ref_pay", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_refunds"),
    )
    op.create_index("ix_refund_order", "refunds", ["order_id"])

    op.create_table(
        "partner_settlements",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("partner_pharmacy_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("fulfilment_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("procurement_request_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("gross_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("commission_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("net_payable", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("status", sa.String(length=24), server_default="PENDING", nullable=False),
        sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "gross_amount >= 0 AND commission_amount >= 0 AND net_payable >= 0",
            name="ck_settle_amounts_non_neg",
        ),
        sa.ForeignKeyConstraint(["fulfilment_id"], ["fulfilments.id"], name="fk_settle_ful", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["partner_pharmacy_id"], ["partner_pharmacies.id"], name="fk_settle_partner", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["procurement_request_id"], ["procurement_requests.id"], name="fk_settle_proc", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_partner_settlements"),
        sa.UniqueConstraint("fulfilment_id", name="uq_partner_settle_ful"),
    )
    op.create_index(
        "ix_settle_partner_status",
        "partner_settlements",
        ["partner_pharmacy_id", "status"],
    )

    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("reference_type", sa.String(length=40), nullable=True),
        sa.Column("reference_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("is_read", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_notif_user", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_notifications"),
    )
    op.create_index(
        "ix_notif_user_unread",
        "notifications",
        ["user_id", "is_read", "created_at"],
    )


def downgrade() -> None:
    op.drop_table("notifications")
    op.drop_table("partner_settlements")
    op.drop_table("refunds")
    op.drop_table("payment_transactions")
    op.drop_table("payments")
