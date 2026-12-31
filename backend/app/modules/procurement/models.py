"""SQLAlchemy models for procurement requests, items, and immutable sourcing events."""

from datetime import datetime
from decimal import Decimal
from typing import Any
import uuid

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin, utc_now


class ProcurementRequest(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "procurement_requests"
    __table_args__ = (
        Index("ix_proc_req_partner_status", "partner_pharmacy_id", "status"),
        Index("ix_proc_req_fulfilment", "fulfilment_id"),
        Index(
            "uq_proc_req_active_ful",
            "fulfilment_id",
            unique=True,
            postgresql_where=text("status NOT IN ('REJECTED', 'CANCELLED', 'EXPIRED')"),
            sqlite_where=text("status NOT IN ('REJECTED', 'CANCELLED', 'EXPIRED')"),
        ),
    )

    request_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    fulfilment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("fulfilments.id", name="fk_proc_req_ful", ondelete="RESTRICT"),
        nullable=False,
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("orders.id", name="fk_proc_req_order", ondelete="RESTRICT"),
        nullable=False,
    )
    partner_pharmacy_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("partner_pharmacies.id", name="fk_proc_req_partner", ondelete="RESTRICT"),
        nullable=False,
    )
    requested_by_admin_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", name="fk_proc_req_admin", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    partner_remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
    responded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    items: Mapped[list["ProcurementItem"]] = relationship(
        back_populates="procurement_request",
        cascade="all, delete-orphan",
    )
    events: Mapped[list["ProcurementEvent"]] = relationship(
        back_populates="procurement_request",
        cascade="all, delete-orphan",
        order_by="ProcurementEvent.created_at",
    )


class ProcurementItem(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "procurement_items"
    __table_args__ = (
        CheckConstraint("requested_qty > 0", name="ck_proc_items_req_qty_pos"),
    )

    procurement_request_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("procurement_requests.id", name="fk_proc_item_req", ondelete="CASCADE"),
        nullable=False,
    )
    order_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("order_items.id", name="fk_proc_item_oi", ondelete="RESTRICT"),
        nullable=False,
    )
    medicine_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("medicines.id", name="fk_proc_item_med", ondelete="RESTRICT"),
        nullable=False,
    )
    requested_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    confirmed_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confirmed_unit_price: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), nullable=True
    )
    batch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("medicine_batches.id", name="fk_proc_item_batch", ondelete="RESTRICT"),
        nullable=True,
    )

    procurement_request: Mapped["ProcurementRequest"] = relationship(
        back_populates="items"
    )


class ProcurementEvent(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "procurement_events"
    __table_args__ = (
        Index("ix_proc_events_req_time", "procurement_request_id", "created_at"),
    )

    procurement_request_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("procurement_requests.id", name="fk_proc_ev_req", ondelete="CASCADE"),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", name="fk_proc_ev_actor", ondelete="SET NULL"),
        nullable=True,
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False
    )

    procurement_request: Mapped["ProcurementRequest"] = relationship(
        back_populates="events"
    )
