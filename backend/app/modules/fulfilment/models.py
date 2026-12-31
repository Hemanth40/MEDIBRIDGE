"""SQLAlchemy models for fulfilment packages and package line items."""

from decimal import Decimal
import uuid

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, Numeric, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Fulfilment(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "fulfilments"
    __table_args__ = (
        Index("ix_fulfilments_order", "order_id"),
        Index("ix_fulfilments_partner_status", "partner_pharmacy_id", "status"),
    )

    package_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("orders.id", name="fk_ful_order", ondelete="RESTRICT"),
        nullable=False,
    )
    source_type: Mapped[str] = mapped_column(String(16), nullable=False)
    inventory_location_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("inventory_locations.id", name="fk_ful_inv_loc", ondelete="RESTRICT"),
        nullable=False,
    )
    partner_pharmacy_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("partner_pharmacies.id", name="fk_ful_partner", ondelete="RESTRICT"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(String(36), nullable=False)
    package_subtotal: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    authorized_delivery_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True
    )
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    order: Mapped["Order"] = relationship(back_populates="fulfilments")
    items: Mapped[list["FulfilmentItem"]] = relationship(
        back_populates="fulfilment",
        cascade="all, delete-orphan",
    )


class FulfilmentItem(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "fulfilment_items"
    __table_args__ = (CheckConstraint("quantity > 0", name="ck_ful_items_qty_pos"),)

    fulfilment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("fulfilments.id", name="fk_ful_item_ful", ondelete="CASCADE"),
        nullable=False,
    )
    order_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("order_items.id", name="fk_ful_item_oi", ondelete="RESTRICT"),
        nullable=False,
    )
    medicine_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("medicines.id", name="fk_ful_item_med", ondelete="RESTRICT"),
        nullable=False,
    )
    batch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("medicine_batches.id", name="fk_ful_item_batch", ondelete="RESTRICT"),
        nullable=True,
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    fulfilment: Mapped["Fulfilment"] = relationship(back_populates="items")
