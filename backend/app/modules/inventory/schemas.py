"""Pydantic schemas for Hub inventory, batches, movements, reservations, and alerts."""

from datetime import date, datetime
from decimal import Decimal
import uuid

from pydantic import BaseModel, Field


class HubStockInRequest(BaseModel):
    medicine_id: uuid.UUID
    batch_number: str = Field(min_length=2, max_length=80)
    manufactured_date: date | None = None
    expiry_date: date
    quantity: int = Field(ge=1, le=100000)
    unit_cost: Decimal = Field(ge=Decimal("0"))
    reorder_threshold: int = Field(default=20, ge=0, le=10000)
    notes: str | None = Field(default=None, max_length=500)


class HubAdjustRequest(BaseModel):
    hub_inventory_id: uuid.UUID
    movement_type: str = Field(pattern=r"^(ADJUST|EXPIRE_WRITEOFF|RETURN)$")
    quantity_delta: int
    notes: str = Field(min_length=3, max_length=500)


class BatchRecallRequest(BaseModel):
    is_recalled: bool
    reason: str = Field(min_length=3, max_length=500)


class HubInventoryItemOut(BaseModel):
    id: uuid.UUID
    location_id: uuid.UUID
    location_code: str
    medicine_id: uuid.UUID
    sku: str
    brand_name: str
    generic_name: str
    strength: str
    batch_id: uuid.UUID
    batch_number: str
    manufactured_date: date | None
    expiry_date: date
    is_recalled: bool
    is_expired: bool
    total_quantity: int
    reserved_quantity: int
    available_quantity: int
    reorder_threshold: int
    unit_cost: Decimal
    updated_at: datetime


class InventoryMovementOut(BaseModel):
    id: uuid.UUID
    source_type: str
    inventory_location_id: uuid.UUID
    medicine_id: uuid.UUID
    batch_id: uuid.UUID
    movement_type: str
    quantity_delta: int
    reserved_delta: int
    balance_total_after: int
    balance_reserved_after: int
    reference_type: str | None
    reference_id: uuid.UUID | None
    actor_user_id: uuid.UUID | None
    notes: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class LowStockMedicineAlert(BaseModel):
    medicine_id: uuid.UUID
    sku: str
    brand_name: str
    strength: str
    available_quantity: int
    reorder_threshold: int


class ExpiringBatchAlert(BaseModel):
    hub_inventory_id: uuid.UUID
    medicine_id: uuid.UUID
    brand_name: str
    batch_number: str
    expiry_date: date
    days_remaining: int
    total_quantity: int
    available_quantity: int


class InventoryAlertsResponse(BaseModel):
    low_stock: list[LowStockMedicineAlert]
    expiring_soon: list[ExpiringBatchAlert]
    expired_with_stock: list[ExpiringBatchAlert]
