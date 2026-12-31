"""SQLAlchemy models for medicine batches, inventory locations, hub stock, movements, and reservations."""

from datetime import date, datetime
from decimal import Decimal
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin, utc_now


class MedicineBatch(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "medicine_batches"
    __table_args__ = (
        UniqueConstraint(
            "medicine_id",
            "batch_number",
            "owner_location_id",
            name="uq_med_batches_med_batch_loc",
        ),
        Index("ix_med_batches_med_expiry", "medicine_id", "expiry_date"),
    )

    medicine_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("medicines.id", ondelete="RESTRICT"),
        nullable=False,
    )
    owner_location_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "inventory_locations.id",
            name="fk_med_batches_location",
            ondelete="RESTRICT",
        ),
        nullable=True,
    )
    batch_number: Mapped[str] = mapped_column(String(80), nullable=False)
    manufactured_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    is_recalled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False
    )


class InventoryLocation(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "inventory_locations"
    __table_args__ = (
        CheckConstraint(
            "(location_type = 'HUB' AND partner_pharmacy_id IS NULL) OR "
            "(location_type = 'PARTNER' AND partner_pharmacy_id IS NOT NULL)",
            name="ck_inv_locations_type_partner",
        ),
    )

    location_type: Mapped[str] = mapped_column(String(16), nullable=False)
    partner_pharmacy_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "partner_pharmacies.id",
            name="fk_inv_loc_partner_pharmacy",
            ondelete="RESTRICT",
        ),
        unique=True,
        nullable=True,
    )
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    address: Mapped[str] = mapped_column(Text, nullable=False)
    latitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    longitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False
    )


class HubInventory(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "hub_inventory"
    __table_args__ = (
        UniqueConstraint(
            "location_id",
            "medicine_id",
            "batch_id",
            name="uq_hub_inv_loc_med_batch",
        ),
        CheckConstraint(
            "total_quantity >= 0 AND reserved_quantity >= 0 AND reserved_quantity <= total_quantity",
            name="ck_hub_inv_qty_bounds",
        ),
        Index("ix_hub_inv_med", "medicine_id"),
    )

    location_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("inventory_locations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    medicine_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("medicines.id", ondelete="RESTRICT"),
        nullable=False,
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("medicine_batches.id", ondelete="RESTRICT"),
        nullable=False,
    )
    total_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    reserved_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    available_quantity: Mapped[int] = mapped_column(
        Integer,
        Computed("total_quantity - reserved_quantity", persisted=True),
        nullable=False,
    )
    reorder_threshold: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
        nullable=False,
    )

    location: Mapped["InventoryLocation"] = relationship()
    batch: Mapped["MedicineBatch"] = relationship()


class InventoryMovement(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "inventory_movements"
    __table_args__ = (
        Index("ix_inv_mov_med_time", "medicine_id", "created_at"),
        Index("ix_inv_mov_ref", "reference_type", "reference_id"),
    )

    source_type: Mapped[str] = mapped_column(String(16), nullable=False)
    inventory_location_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "inventory_locations.id", name="fk_inv_mov_loc", ondelete="RESTRICT"
        ),
        nullable=False,
    )
    medicine_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("medicines.id", ondelete="RESTRICT"),
        nullable=False,
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("medicine_batches.id", ondelete="RESTRICT"),
        nullable=False,
    )
    movement_type: Mapped[str] = mapped_column(String(24), nullable=False)
    quantity_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    reserved_delta: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    balance_total_after: Mapped[int] = mapped_column(Integer, nullable=False)
    balance_reserved_after: Mapped[int] = mapped_column(Integer, nullable=False)
    reference_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    reference_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False
    )


class InventoryReservation(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "inventory_reservations"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_inv_res_qty_positive"),
        Index("ix_inv_res_order_status", "order_id", "status"),
    )

    source_type: Mapped[str] = mapped_column(String(16), nullable=False)
    hub_inventory_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "hub_inventory.id", name="fk_inv_res_hub_inv", ondelete="RESTRICT"
        ),
        nullable=True,
    )
    partner_inventory_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("medicine_batches.id", ondelete="RESTRICT"),
        nullable=False,
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("orders.id", ondelete="RESTRICT"),
        nullable=False,
    )
    order_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("order_items.id", ondelete="RESTRICT"),
        nullable=False,
    )
    fulfilment_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    released_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
