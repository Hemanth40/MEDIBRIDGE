"""Pydantic schemas for shopping cart, checkout, and order lifecycle."""

from datetime import datetime
from decimal import Decimal
import uuid

from pydantic import BaseModel, Field, model_validator

from app.modules.fulfilment.schemas import FulfilmentOut


class CartItemAddRequest(BaseModel):
    medicine_id: uuid.UUID
    quantity: int = Field(default=1, ge=1, le=50)


class CartItemUpdateRequest(BaseModel):
    quantity: int = Field(ge=1, le=50)


class CartItemOut(BaseModel):
    id: uuid.UUID
    medicine_id: uuid.UUID
    brand_name: str
    generic_name: str
    strength: str
    dosage_form: str
    pack_size: str
    rx_required: bool
    unit_price: Decimal
    quantity: int
    line_total: Decimal
    image_url: str | None = None


class CartOut(BaseModel):
    id: uuid.UUID
    items: list[CartItemOut]
    item_count: int
    requires_prescription: bool
    subtotal_amount: Decimal
    delivery_fee: Decimal
    total_amount: Decimal
    free_delivery_threshold: Decimal


class CheckoutRequest(BaseModel):
    delivery_address_id: uuid.UUID
    handover_mode: str = Field(default="DOORSTEP", pattern=r"^(DOORSTEP|MEET_AT_LOCATION)$")
    meet_latitude: Decimal | None = Field(default=None, ge=Decimal("-90"), le=Decimal("90"))
    meet_longitude: Decimal | None = Field(default=None, ge=Decimal("-180"), le=Decimal("180"))
    meet_landmark: str | None = Field(default=None, max_length=200)
    prescription_id: uuid.UUID | None = None
    payment_method: str = Field(default="COD", pattern=r"^(COD|SIMULATED|GATEWAY)$")

    @model_validator(mode="after")
    def validate_meet_coordinates(self) -> "CheckoutRequest":
        if self.handover_mode == "MEET_AT_LOCATION" and (
            self.meet_latitude is None or self.meet_longitude is None
        ):
            raise ValueError(
                "meet_latitude and meet_longitude are required for MEET_AT_LOCATION delivery."
            )
        return self


class OrderItemOut(BaseModel):
    id: uuid.UUID
    medicine_id: uuid.UUID
    medicine_name_snapshot: str
    strength_snapshot: str
    dosage_form_snapshot: str
    rx_required_snapshot: bool
    unit_price: Decimal
    quantity: int
    line_total: Decimal

    model_config = {"from_attributes": True}


class OrderOut(BaseModel):
    id: uuid.UUID
    order_number: str
    customer_id: uuid.UUID
    delivery_address_id: uuid.UUID
    prescription_id: uuid.UUID | None
    handover_mode: str
    meet_latitude: Decimal | None
    meet_longitude: Decimal | None
    meet_landmark: str | None
    status: str
    requires_prescription: bool
    payment_method: str
    payment_status: str
    subtotal_amount: Decimal
    delivery_fee: Decimal
    discount_amount: Decimal
    total_amount: Decimal
    needs_intervention: bool = False
    intervention_reason: str | None = None
    cancellation_reason: str | None
    items: list[OrderItemOut]
    fulfilments: list[FulfilmentOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class OrderCancelRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class AdminOrderDecisionRequest(BaseModel):
    decision: str = Field(pattern=r"^(APPROVED|REJECTED)$")
    remarks: str | None = Field(default=None, max_length=500)


class OrderPolicyOut(BaseModel):
    allow_orders_without_prescription: bool
    testing_mode: bool


class OrderPolicyUpdateRequest(BaseModel):
    allow_orders_without_prescription: bool
