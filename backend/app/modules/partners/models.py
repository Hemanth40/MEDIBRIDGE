"""Partner pharmacy domain model."""

from datetime import datetime
from decimal import Decimal
from typing import Any
import uuid

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    JSON,
    Numeric,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class PartnerPharmacy(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "partner_pharmacies"
    __table_args__ = (
        Index("ix_partner_pharmacies_verification", "verification_status", "operating_status"),
        Index("ix_partner_pharmacies_city_coords", "city", "latitude", "longitude"),
    )

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), unique=True, nullable=False
    )
    pharmacy_name: Mapped[str] = mapped_column(String(180), nullable=False)
    legal_entity_name: Mapped[str] = mapped_column(String(200), nullable=False)
    drug_license_number: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    gst_number: Mapped[str | None] = mapped_column(String(32), nullable=True)
    contact_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    contact_email: Mapped[str] = mapped_column(String(255), nullable=False)
    address_line1: Mapped[str] = mapped_column(String(255), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    state: Mapped[str] = mapped_column(String(100), nullable=False)
    postal_code: Mapped[str] = mapped_column(String(20), nullable=False)
    latitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    longitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    verification_status: Mapped[str] = mapped_column(
        String(24), default="PENDING", nullable=False
    )
    operating_status: Mapped[str] = mapped_column(
        String(24), default="CLOSED", nullable=False
    )
    operating_hours_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    verified_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
