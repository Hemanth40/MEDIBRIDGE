"""Pydantic schemas for multi-source fulfilment planning, packages, and reassignment."""

from datetime import date, datetime
from decimal import Decimal
import uuid

from pydantic import BaseModel, Field


class FulfilmentItemOut(BaseModel):
    id: uuid.UUID
    order_item_id: uuid.UUID
    medicine_id: uuid.UUID
    medicine_name: str
    strength: str
    batch_id: uuid.UUID | None
    quantity: int
    unit_price: Decimal


class FulfilmentProcurementSummaryOut(BaseModel):
    id: uuid.UUID
    request_code: str
    partner_pharmacy_id: uuid.UUID
    partner_pharmacy_name: str | None
    status: str
    expires_at: datetime
    partner_remarks: str | None
    responded_at: datetime | None


class FulfilmentOut(BaseModel):
    id: uuid.UUID
    package_code: str
    order_id: uuid.UUID
    source_type: str
    inventory_location_id: uuid.UUID
    location_name: str
    partner_pharmacy_id: uuid.UUID | None
    partner_pharmacy_name: str | None
    status: str
    package_subtotal: Decimal
    authorized_delivery_id: uuid.UUID | None
    failure_reason: str | None
    items: list[FulfilmentItemOut]
    procurement_requests: list[FulfilmentProcurementSummaryOut]
    created_at: datetime
    updated_at: datetime


class PartnerCandidateItemQuoteOut(BaseModel):
    order_item_id: uuid.UUID
    medicine_id: uuid.UUID
    medicine_name: str
    needed_qty: int
    available_qty: int
    unit_price: Decimal
    nearest_expiry: date


class PartnerCandidateOut(BaseModel):
    partner_pharmacy_id: uuid.UUID
    pharmacy_name: str
    city: str
    verification_status: str
    operating_status: str
    distance_km: Decimal | None
    covers_all_needed_items: bool
    covered_item_count: int
    total_needed_items: int
    estimated_subtotal: Decimal
    already_rejected_for_order: bool
    score: Decimal
    item_quotes: list[PartnerCandidateItemQuoteOut]


class AllocationLinePlanOut(BaseModel):
    order_item_id: uuid.UUID
    medicine_id: uuid.UUID
    medicine_name: str
    strength: str
    requested_qty: int
    hub_available_qty: int
    hub_allocated_qty: int
    partner_needed_qty: int
    recommended_partner_id: uuid.UUID | None
    recommended_partner_name: str | None
    uncovered_qty: int
    eligible_partners: list[PartnerCandidateOut]


class AllocationPlanOut(BaseModel):
    order_id: uuid.UUID
    order_number: str
    order_status: str
    requires_prescription: bool
    prescription_approved: bool
    can_auto_allocate: bool
    needs_intervention: bool
    intervention_reason: str | None
    lines: list[AllocationLinePlanOut]
    candidate_partners: list[PartnerCandidateOut]


class OrderAllocateRequest(BaseModel):
    partner_overrides: dict[str, uuid.UUID] = Field(default_factory=dict)
    preferred_partner_id: uuid.UUID | None = None
    expires_in_minutes: int = Field(default=30, ge=5, le=720)


class OrderAllocationResultOut(BaseModel):
    order_id: uuid.UUID
    order_number: str
    order_status: str
    allocated: bool
    needs_intervention: bool
    intervention_reason: str | None
    packages: list[FulfilmentOut]
    procurement_requests_created: list[str]
    plan: AllocationPlanOut


class ReassignPartnerRequest(BaseModel):
    partner_pharmacy_id: uuid.UUID
    expires_in_minutes: int = Field(default=30, ge=5, le=720)


class HubAdvanceRequest(BaseModel):
    target_status: str = Field(pattern=r"^(PREPARING|READY_FOR_PICKUP)$")
    notes: str | None = Field(default=None, max_length=300)
