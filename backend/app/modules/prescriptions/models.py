"""SQLAlchemy models for prescriptions, AI extractions, items, and pharmacist reviews."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any
import uuid

from sqlalchemy import (
    Boolean,
    Date,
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
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin, utc_now


class Prescription(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "prescriptions"
    __table_args__ = (
        Index("ix_prescriptions_customer_created", "customer_id", "created_at"),
        Index("ix_prescriptions_status_created", "status", "created_at"),
    )

    customer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    file_storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="UPLOADED", nullable=False
    )
    replaced_from_prescription_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("prescriptions.id", ondelete="SET NULL"),
        nullable=True,
    )
    customer_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    extractions: Mapped[list["PrescriptionExtraction"]] = relationship(
        back_populates="prescription",
        cascade="all, delete-orphan",
        order_by="desc(PrescriptionExtraction.created_at)",
    )
    items: Mapped[list["PrescriptionItem"]] = relationship(
        back_populates="prescription",
        cascade="all, delete-orphan",
        order_by="PrescriptionItem.id",
    )
    reviews: Mapped[list["PrescriptionReview"]] = relationship(
        back_populates="prescription",
        cascade="all, delete-orphan",
        order_by="desc(PrescriptionReview.reviewed_at)",
    )


class PrescriptionExtraction(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "prescription_extractions"
    __table_args__ = (
        Index("ix_rx_extractions_rx_created", "prescription_id", "created_at"),
    )

    prescription_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("prescriptions.id", ondelete="CASCADE"),
        nullable=False,
    )
    engine: Mapped[str] = mapped_column(String(24), nullable=False)
    model_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    doctor_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    doctor_registration_no: Mapped[str | None] = mapped_column(String(80), nullable=True)
    clinic_name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    patient_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    prescribed_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    overall_confidence: Mapped[Decimal | None] = mapped_column(
        Numeric(4, 3), nullable=True
    )
    warnings_json: Mapped[list[str]] = mapped_column(
        JSON, default=list, nullable=False
    )
    raw_response_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False
    )

    prescription: Mapped["Prescription"] = relationship(back_populates="extractions")
    items: Mapped[list["PrescriptionItem"]] = relationship(
        back_populates="extraction",
        cascade="all, delete-orphan",
    )


class PrescriptionItem(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "prescription_items"
    __table_args__ = (Index("ix_rx_items_rx", "prescription_id"),)

    extraction_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("prescription_extractions.id", ondelete="CASCADE"),
        nullable=False,
    )
    prescription_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("prescriptions.id", ondelete="CASCADE"),
        nullable=False,
    )
    raw_line: Mapped[str | None] = mapped_column(Text, nullable=True)
    extracted_medicine_name: Mapped[str | None] = mapped_column(
        String(200), nullable=True
    )
    extracted_strength: Mapped[str | None] = mapped_column(String(64), nullable=True)
    extracted_dosage_form: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    dosage: Mapped[str | None] = mapped_column(String(80), nullable=True)
    frequency: Mapped[str | None] = mapped_column(String(80), nullable=True)
    duration: Mapped[str | None] = mapped_column(String(80), nullable=True)
    quantity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 3), nullable=True)
    matched_medicine_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("medicines.id", ondelete="SET NULL"),
        nullable=True,
    )
    match_score: Mapped[Decimal | None] = mapped_column(Numeric(4, 3), nullable=True)
    pharmacist_medicine_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("medicines.id", ondelete="SET NULL"),
        nullable=True,
    )
    pharmacist_corrected_name: Mapped[str | None] = mapped_column(
        String(200), nullable=True
    )
    pharmacist_corrected_strength: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    pharmacist_corrected_quantity: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )
    is_confirmed_by_pharmacist: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )

    extraction: Mapped["PrescriptionExtraction"] = relationship(back_populates="items")
    prescription: Mapped["Prescription"] = relationship(back_populates="items")


class PrescriptionReview(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "prescription_reviews"
    __table_args__ = (
        Index("ix_rx_reviews_rx_time", "prescription_id", "reviewed_at"),
    )

    prescription_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("prescriptions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    pharmacist_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("pharmacist_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    remarks: Mapped[str] = mapped_column(Text, nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False
    )

    prescription: Mapped["Prescription"] = relationship(back_populates="reviews")
