"""Partner pharmacy inventory model (strictly separate from Hub inventory)."""

from datetime import datetime
from decimal import Decimal
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, UUIDPrimaryKeyMixin, utc_now


class PartnerInventory(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "partner_inventory"
    __table_args__ = (
        UniqueConstraint(
            "partner_pharmacy_id",
            "medicine_id",
            "batch_id",
            name="uq_partner_inv_partner_med_batch",
        ),
        CheckConstraint(
            "total_quantity >= 0 AND reserved_quantity >= 0 AND reserved_quantity <= total_quantity AND partner_price >= 0",
            name="ck_partner_inv_bounds",
        ),
        Index(
            "ix_partner_inv_med_avail",
            "medicine_id",
            "is_available",
        ),
    )

    partner_pharmacy_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("partner_pharmacies.id", name="fk_pinv_partner", ondelete="RESTRICT"),
        nullable=False,
    )
    location_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("inventory_locations.id", name="fk_pinv_loc", ondelete="RESTRICT"),
        nullable=False,
    )
    medicine_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("medicines.id", name="fk_pinv_med", ondelete="RESTRICT"),
        nullable=False,
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("medicine_batches.id", name="fk_pinv_batch", ondelete="RESTRICT"),
        nullable=False,
    )
    total_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    reserved_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    available_quantity: Mapped[int] = mapped_column(
        Integer,
        Computed("total_quantity - reserved_quantity", persisted=True),
        nullable=False,
    )
    partner_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
        nullable=False,
    )

    partner_pharmacy = relationship("PartnerPharmacy")
    location = relationship("InventoryLocation")
    batch = relationship("MedicineBatch")
