"""Pydantic schemas for AI prescription extraction and pharmacist clinical review."""

from datetime import date, datetime
from decimal import Decimal
import uuid

from pydantic import BaseModel, Field


class AIExtractedMedicineItem(BaseModel):
    """Strict nullable extraction item — never invent missing fields."""

    raw_line: str | None = Field(
        default=None,
        description="Verbatim line from prescription if legible, else null.",
    )
    medicine_name: str | None = Field(
        default=None,
        description="Medicine brand or generic name only if clearly legible, else null.",
    )
    strength: str | None = Field(
        default=None,
        description="Strength such as '500 mg' only if explicitly written, else null.",
    )
    dosage_form: str | None = Field(
        default=None,
        description="Dosage form such as TABLET, CAPSULE, SYRUP only if stated, else null.",
    )
    dosage: str | None = Field(
        default=None,
        description="Single-dose instruction e.g. '1 tablet' only if written, else null.",
    )
    frequency: str | None = Field(
        default=None,
        description="Frequency e.g. 'BD', 'twice daily', '1-0-1' only if written, else null.",
    )
    duration: str | None = Field(
        default=None,
        description="Duration e.g. '5 days' only if written, else null.",
    )
    quantity: int | None = Field(
        default=None,
        ge=1,
        le=500,
        description="Dispense quantity only if explicitly written, else null.",
    )
    confidence: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Model legibility confidence between 0 and 1.",
    )


class AIExtractionSchema(BaseModel):
    """Structured Gemini response schema with anti-hallucination nullable fields."""

    doctor_name: str | None = None
    doctor_registration_no: str | None = None
    clinic_name: str | None = None
    patient_name: str | None = None
    prescribed_date: date | None = None
    overall_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    is_readable: bool = True
    warnings: list[str] = Field(default_factory=list)
    items: list[AIExtractedMedicineItem] = Field(default_factory=list)


class MatchedMedicineSummary(BaseModel):
    id: uuid.UUID
    brand_name: str
    generic_name: str
    strength: str
    dosage_form: str
    selling_price: Decimal
    rx_required: bool


class PrescriptionItemOut(BaseModel):
    id: uuid.UUID
    raw_line: str | None
    extracted_medicine_name: str | None
    extracted_strength: str | None
    extracted_dosage_form: str | None
    dosage: str | None
    frequency: str | None
    duration: str | None
    quantity: int | None
    confidence: Decimal | None
    matched_medicine_id: uuid.UUID | None
    match_score: Decimal | None
    matched_medicine: MatchedMedicineSummary | None = None
    pharmacist_medicine_id: uuid.UUID | None
    pharmacist_corrected_name: str | None
    pharmacist_corrected_strength: str | None
    pharmacist_corrected_quantity: int | None
    is_confirmed_by_pharmacist: bool


class PrescriptionExtractionOut(BaseModel):
    id: uuid.UUID
    engine: str
    model_name: str | None
    doctor_name: str | None
    doctor_registration_no: str | None
    clinic_name: str | None
    patient_name: str | None
    prescribed_date: date | None
    overall_confidence: Decimal | None
    warnings: list[str]
    created_at: datetime


class PrescriptionReviewOut(BaseModel):
    id: uuid.UUID
    pharmacist_id: uuid.UUID
    pharmacist_name: str | None = None
    pharmacist_registration_number: str | None = None
    decision: str
    remarks: str
    reviewed_at: datetime

    model_config = {"from_attributes": True}


class PrescriptionOut(BaseModel):
    id: uuid.UUID
    customer_id: uuid.UUID
    original_filename: str
    mime_type: str
    file_size_bytes: int
    status: str
    replaced_from_prescription_id: uuid.UUID | None
    replaced_by_prescription_id: uuid.UUID | None = None
    customer_notes: str | None
    latest_extraction: PrescriptionExtractionOut | None = None
    items: list[PrescriptionItemOut] = Field(default_factory=list)
    unmatched_count: int = 0
    reviews: list[PrescriptionReviewOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class PharmacistItemCorrection(BaseModel):
    item_id: uuid.UUID
    pharmacist_medicine_id: uuid.UUID | None = None
    pharmacist_corrected_name: str | None = Field(default=None, max_length=200)
    pharmacist_corrected_strength: str | None = Field(default=None, max_length=64)
    pharmacist_corrected_quantity: int | None = Field(default=None, ge=1, le=500)
    is_confirmed_by_pharmacist: bool = True


class PrescriptionReviewRequest(BaseModel):
    decision: str = Field(pattern=r"^(APPROVED|REJECTED|CLARIFICATION_REQUIRED)$")
    remarks: str = Field(min_length=3, max_length=1000)
    item_corrections: list[PharmacistItemCorrection] = Field(default_factory=list)


class AttachPrescriptionRequest(BaseModel):
    prescription_id: uuid.UUID
