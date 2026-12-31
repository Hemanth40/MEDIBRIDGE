"""Pydantic schemas for payments, idempotent webhooks, refunds, and partner settlements."""

from datetime import datetime
from decimal import Decimal
from typing import Literal
import uuid

from pydantic import BaseModel, Field


class InitiatePaymentRequest(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=128)


class SimulatePaymentRequest(BaseModel):
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=128)


class PaymentTransactionOut(BaseModel):
    id: uuid.UUID
    external_event_id: str | None
    tx_type: str
    status: str
    amount: Decimal
    signature_verified: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class PaymentOut(BaseModel):
    id: uuid.UUID
    order_id: uuid.UUID
    idempotency_key: str
    method: str
    amount: Decimal
    currency: str
    status: str
    gateway_order_ref: str | None
    transactions: list[PaymentTransactionOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class RefundOut(BaseModel):
    id: uuid.UUID
    payment_id: uuid.UUID
    order_id: uuid.UUID
    order_number: str | None = None
    amount: Decimal
    reason: str
    status: str
    external_refund_ref: str | None
    processed_at: datetime | None
    created_at: datetime


class OrderBillingOut(BaseModel):
    order_id: uuid.UUID
    order_number: str
    payment_method: str
    payment_status: str
    total_amount: Decimal
    payments: list[PaymentOut]
    refunds: list[RefundOut]


class WebhookResultOut(BaseModel):
    processed: bool
    duplicate: bool
    event_id: str
    payment_id: uuid.UUID | None
    payment_status: str | None


class AdminProcessRefundRequest(BaseModel):
    external_refund_ref: str | None = Field(default=None, max_length=128)


class PartnerSettlementOut(BaseModel):
    id: uuid.UUID
    partner_pharmacy_id: uuid.UUID
    partner_pharmacy_name: str | None = None
    fulfilment_id: uuid.UUID
    package_code: str | None = None
    order_id: uuid.UUID | None = None
    order_number: str | None = None
    procurement_request_id: uuid.UUID
    gross_amount: Decimal
    commission_amount: Decimal
    net_payable: Decimal
    status: str
    settled_at: datetime | None
    created_at: datetime


class UpdateSettlementStatusRequest(BaseModel):
    status: Literal["APPROVED", "SETTLED"]
