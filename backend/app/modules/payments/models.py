"""SQLAlchemy models for payments, webhook-idempotent transactions, refunds, and partner settlements."""

from datetime import datetime
from decimal import Decimal
from typing import Any
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    JSON,
    Numeric,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin, utc_now


class Payment(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "payments"
    __table_args__ = (
        Index("ix_pay_order", "order_id"),
        CheckConstraint("amount >= 0", name="ck_pay_amount_non_neg"),
    )

    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("orders.id", name="fk_pay_order", ondelete="RESTRICT"),
        nullable=False,
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    method: Mapped[str] = mapped_column(String(24), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="PENDING", nullable=False)
    gateway_order_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)

    transactions: Mapped[list["PaymentTransaction"]] = relationship(
        back_populates="payment",
        cascade="all, delete-orphan",
        order_by="PaymentTransaction.created_at.desc()",
    )


class PaymentTransaction(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "payment_transactions"
    __table_args__ = (
        Index("ix_pay_tx_pay_time", "payment_id", "created_at"),
    )

    payment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("payments.id", name="fk_pay_tx_pay", ondelete="CASCADE"),
        nullable=False,
    )
    external_event_id: Mapped[str | None] = mapped_column(
        String(128), unique=True, nullable=True
    )
    tx_type: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    signature_verified: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    raw_payload_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        server_default=func.now(),
        nullable=False,
    )

    payment: Mapped["Payment"] = relationship(back_populates="transactions")


class Refund(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "refunds"
    __table_args__ = (
        Index("ix_refund_order", "order_id"),
        CheckConstraint("amount >= 0", name="ck_refund_amount_non_neg"),
    )

    payment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("payments.id", name="fk_ref_pay", ondelete="RESTRICT"),
        nullable=False,
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("orders.id", name="fk_ref_order", ondelete="RESTRICT"),
        nullable=False,
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="PENDING", nullable=False)
    initiated_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", name="fk_ref_admin", ondelete="SET NULL"),
        nullable=True,
    )
    external_refund_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        server_default=func.now(),
        nullable=False,
    )


class PartnerSettlement(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "partner_settlements"
    __table_args__ = (
        Index("ix_settle_partner_status", "partner_pharmacy_id", "status"),
        CheckConstraint(
            "gross_amount >= 0 AND commission_amount >= 0 AND net_payable >= 0",
            name="ck_settle_amounts_non_neg",
        ),
    )

    partner_pharmacy_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("partner_pharmacies.id", name="fk_settle_partner", ondelete="RESTRICT"),
        nullable=False,
    )
    fulfilment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("fulfilments.id", name="fk_settle_ful", ondelete="RESTRICT"),
        unique=True,
        nullable=False,
    )
    procurement_request_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("procurement_requests.id", name="fk_settle_proc", ondelete="RESTRICT"),
        nullable=False,
    )
    gross_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    commission_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    net_payable: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="PENDING", nullable=False)
    settled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        server_default=func.now(),
        nullable=False,
    )
