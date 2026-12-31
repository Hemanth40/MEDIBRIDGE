"""Schemas for partner pharmacy profile, verification, dashboard, and inventory."""

from datetime import date, datetime
from decimal import Decimal
import uuid

from pydantic import BaseModel, Field


class PartnerPharmacyOut(BaseModel):
    id: uuid.UUID
    owner_user_id: uuid.UUID
    pharmacy_name: str
    legal_entity_name: str
    drug_license_number: str
    gst_number: str | None
    contact_phone: str
    contact_email: str
    address_line1: str
    city: str
    state: str
    postal_code: str
    latitude: Decimal
    longitude: Decimal
    verification_status: str
    operating_status: str
    verified_at: datetime | None
    rejection_reason: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class PartnerVerificationAction(BaseModel):
    decision: str = Field(pattern=r"^(APPROVED|SUSPENDED|REJECTED)$")
    reason: str | None = Field(default=None, max_length=500)


class PartnerOperatingStatusUpdate(BaseModel):
    operating_status: str = Field(pattern=r"^(OPEN|BUSY|CLOSED)$")


class PartnerInventoryCreate(BaseModel):
    medicine_id: uuid.UUID
    batch_number: str = Field(min_length=2, max_length=80)
    manufactured_date: date | None = None
    expiry_date: date
    quantity: int = Field(ge=1, le=100000)
    partner_price: Decimal = Field(ge=Decimal("0"))
    is_available: bool = True


class PartnerInventoryUpdate(BaseModel):
    total_quantity: int | None = Field(default=None, ge=0, le=100000)
    partner_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    is_available: bool | None = None


class PartnerInventoryItemOut(BaseModel):
    id: uuid.UUID
    partner_pharmacy_id: uuid.UUID
    location_id: uuid.UUID
    medicine_id: uuid.UUID
    sku: str
    brand_name: str
    generic_name: str
    strength: str
    batch_id: uuid.UUID
    batch_number: str
    expiry_date: date
    is_recalled: bool
    is_expired: bool
    total_quantity: int
    reserved_quantity: int
    available_quantity: int
    partner_price: Decimal
    is_available: bool
    updated_at: datetime


class PartnerDashboardOut(BaseModel):
    partner_id: uuid.UUID
    pharmacy_name: str
    verification_status: str
    operating_status: str
    incoming_requests: int
    accepted_requests: int
    pending_preparation: int
    completed_handovers: int
    inventory_batches: int
    total_available_units: int
