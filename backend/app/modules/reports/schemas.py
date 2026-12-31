"""Pydantic schemas for Admin operational reports across all 8 required dimensions."""

from decimal import Decimal
import uuid

from pydantic import BaseModel


class TopMedicineSalesOut(BaseModel):
    medicine_id: uuid.UUID
    medicine_name: str
    strength: str
    units_sold: int
    revenue: Decimal


class OrdersReportOut(BaseModel):
    total_orders: int
    pending_review: int
    awaiting_pharmacist: int
    approved: int
    processing: int
    partially_fulfilled: int
    out_for_delivery: int
    completed: int
    cancelled: int
    refunded: int


class RevenueReportOut(BaseModel):
    gross_order_value: Decimal
    captured_revenue: Decimal
    cod_captured: Decimal
    online_captured: Decimal
    refund_pending_amount: Decimal
    refunded_amount: Decimal


class InventoryReportOut(BaseModel):
    hub_batches: int
    hub_total_units: int
    hub_reserved_units: int
    hub_available_units: int
    low_stock_medicines: int
    expiring_within_30d_batches: int
    expired_batches_with_stock: int


class PartnerSourcingReportOut(BaseModel):
    total_requests: int
    accepted_or_reserved: int
    rejected: int
    completed: int
    settlements_gross: Decimal
    settlements_net_payable: Decimal
    settlements_settled: Decimal


class DeliveryPerformanceReportOut(BaseModel):
    total_deliveries: int
    active_deliveries: int
    delivered_count: int
    otp_verified_count: int
    avg_estimated_distance_m: int


class CancellationsReportOut(BaseModel):
    cancelled_or_rejected_orders: int
    refund_pending_orders: int
    refunded_orders: int
    recent_reasons: list[str]


class AdminReportsSummaryOut(BaseModel):
    orders: OrdersReportOut
    revenue: RevenueReportOut
    top_medicines: list[TopMedicineSalesOut]
    inventory: InventoryReportOut
    partner_sourcing: PartnerSourcingReportOut
    delivery_performance: DeliveryPerformanceReportOut
    cancellations: CancellationsReportOut
