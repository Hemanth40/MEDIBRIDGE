"""Pydantic schemas for partner procurement / sourcing requests."""

from datetime import datetime
from decimal import Decimal
import uuid

from pydantic import BaseModel, Field


class ProcurementCreateItemInput(BaseModel):
    order_item_id: uuid.UUID
    requested_qty: int = Field(ge=1, le=500)


class AdminCreateProcurementRequest(BaseModel):
    order_id: uuid.UUID
    partner_pharmacy_id: uuid.UUID
    items: list[ProcurementCreateItemInput] = Field(min_length=1)
    expires_in_minutes: int = Field(default=30, ge=5, le=1440)


class PartnerAcceptItemInput(BaseModel):
    procurement_item_id: uuid.UUID
    confirmed_qty: int = Field(ge=1, le=500)
    confirmed_unit_price: Decimal = Field(ge=Decimal("0"))


class PartnerAcceptRequest(BaseModel):
    items: list[PartnerAcceptItemInput] = Field(min_length=1)
    remarks: str | None = Field(default=None, max_length=500)


class PartnerRejectRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class ProcurementItemOut(BaseModel):
    id: uuid.UUID
    order_item_id: uuid.UUID
    medicine_id: uuid.UUID
    medicine_name: str
    strength: str
    requested_qty: int
    confirmed_qty: int | None
    confirmed_unit_price: Decimal | None


class ProcurementEventOut(BaseModel):
    id: uuid.UUID
    event_type: str
    actor_user_id: uuid.UUID | None
    metadata_json: dict
    created_at: datetime

    model_config = {"from_attributes": True}


class ProcurementRequestOut(BaseModel):
    id: uuid.UUID
    request_code: str
    fulfilment_id: uuid.UUID
    order_id: uuid.UUID
    partner_pharmacy_id: uuid.UUID
    partner_pharmacy_name: str | None = None
    fulfilment_status: str
    has_authorized_delivery: bool
    status: str
    expires_at: datetime
    partner_remarks: str | None
    responded_at: datetime | None
    items: list[ProcurementItemOut]
    events: list[ProcurementEventOut]
    created_at: datetime
    updated_at: datetime
