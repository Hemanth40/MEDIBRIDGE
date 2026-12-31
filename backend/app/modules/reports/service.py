"""Database-backed operational reports across orders, revenue, sales, inventory, sourcing, delivery, cancellations."""

from decimal import Decimal

from sqlalchemy import case, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.deliveries.models import Delivery, ProofOfDelivery
from app.modules.inventory.models import HubInventory
from app.modules.inventory.service import InventoryService
from app.modules.orders.models import Order, OrderItem
from app.modules.payments.models import PartnerSettlement, Refund
from app.modules.procurement.models import ProcurementRequest
from app.modules.reports.schemas import (
    AdminReportsSummaryOut,
    CancellationsReportOut,
    DeliveryPerformanceReportOut,
    InventoryReportOut,
    OrdersReportOut,
    PartnerSourcingReportOut,
    RevenueReportOut,
    TopMedicineSalesOut,
)


class ReportsService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_summary(self) -> AdminReportsSummaryOut:
        status_rows = (
            await self.db.execute(
                select(Order.status, func.count(Order.id)).group_by(Order.status)
            )
        ).all()
        status_counts = {str(st): int(cnt) for st, cnt in status_rows}
        total_orders = sum(status_counts.values())

        rev_row = (
            await self.db.execute(
                select(
                    func.coalesce(
                        func.sum(
                            case(
                                (Order.status.notin_(["CANCELLED", "REJECTED", "REFUND_PENDING", "REFUNDED"]), Order.total_amount),
                                else_=Decimal("0.00"),
                            )
                        ),
                        Decimal("0.00"),
                    ),
                    func.coalesce(
                        func.sum(
                            case(
                                (Order.payment_status == "CAPTURED", Order.total_amount),
                                else_=Decimal("0.00"),
                            )
                        ),
                        Decimal("0.00"),
                    ),
                    func.coalesce(
                        func.sum(
                            case(
                                (
                                    (Order.payment_status == "CAPTURED") & (Order.payment_method == "COD"),
                                    Order.total_amount,
                                ),
                                else_=Decimal("0.00"),
                            )
                        ),
                        Decimal("0.00"),
                    ),
                    func.coalesce(
                        func.sum(
                            case(
                                (
                                    (Order.payment_status == "CAPTURED") & (Order.payment_method != "COD"),
                                    Order.total_amount,
                                ),
                                else_=Decimal("0.00"),
                            )
                        ),
                        Decimal("0.00"),
                    ),
                )
            )
        ).one()
        gross_value, captured_total, cod_captured, online_captured = (
            Decimal(rev_row[0]),
            Decimal(rev_row[1]),
            Decimal(rev_row[2]),
            Decimal(rev_row[3]),
        )

        cancel_rows = (
            await self.db.execute(
                select(Order.order_number, Order.cancellation_reason)
                .where(
                    Order.status.in_(["CANCELLED", "REJECTED", "REFUND_PENDING", "REFUNDED"]),
                    Order.cancellation_reason.is_not(None),
                )
                .order_by(desc(Order.created_at))
                .limit(6)
            )
        ).all()
        cancel_reasons = [f"{num}: {reason}" for num, reason in cancel_rows]

        refund_row = (
            await self.db.execute(
                select(
                    func.coalesce(
                        func.sum(case((Refund.status == "PENDING", Refund.amount), else_=Decimal("0.00"))),
                        Decimal("0.00"),
                    ),
                    func.coalesce(
                        func.sum(case((Refund.status == "PROCESSED", Refund.amount), else_=Decimal("0.00"))),
                        Decimal("0.00"),
                    ),
                )
            )
        ).one()
        refund_pending_amt, refunded_amt = Decimal(refund_row[0]), Decimal(refund_row[1])

        top_rows = (
            await self.db.execute(
                select(
                    OrderItem.medicine_id,
                    func.max(OrderItem.medicine_name_snapshot).label("medicine_name"),
                    func.max(OrderItem.strength_snapshot).label("strength"),
                    func.coalesce(func.sum(OrderItem.quantity), 0).label("units_sold"),
                    func.coalesce(func.sum(OrderItem.line_total), Decimal("0.00")).label("revenue"),
                )
                .join(Order, OrderItem.order_id == Order.id)
                .where(Order.status.notin_(["CANCELLED", "REJECTED", "REFUND_PENDING", "REFUNDED"]))
                .group_by(OrderItem.medicine_id)
                .order_by(desc("units_sold"), desc("revenue"))
                .limit(8)
            )
        ).all()
        top_meds = [
            TopMedicineSalesOut(
                medicine_id=r.medicine_id,
                medicine_name=r.medicine_name,
                strength=r.strength,
                units_sold=int(r.units_sold),
                revenue=Decimal(r.revenue),
            )
            for r in top_rows
        ]

        hub_agg = (
            await self.db.execute(
                select(
                    func.count(HubInventory.id),
                    func.coalesce(func.sum(HubInventory.total_quantity), 0),
                    func.coalesce(func.sum(HubInventory.reserved_quantity), 0),
                )
            )
        ).one()
        hub_batches = int(hub_agg[0] or 0)
        hub_total_units = int(hub_agg[1] or 0)
        hub_reserved_units = int(hub_agg[2] or 0)
        hub_available_units = hub_total_units - hub_reserved_units

        inv_service = InventoryService(self.db)
        alerts = await inv_service.get_alerts(expiring_days=30)

        proc_rows = (
            await self.db.execute(
                select(ProcurementRequest.status, func.count(ProcurementRequest.id)).group_by(
                    ProcurementRequest.status
                )
            )
        ).all()
        proc_counts = {str(st): int(cnt) for st, cnt in proc_rows}
        total_proc = sum(proc_counts.values())

        settle_row = (
            await self.db.execute(
                select(
                    func.coalesce(func.sum(PartnerSettlement.gross_amount), Decimal("0.00")),
                    func.coalesce(func.sum(PartnerSettlement.net_payable), Decimal("0.00")),
                    func.coalesce(
                        func.sum(
                            case(
                                (PartnerSettlement.status == "SETTLED", PartnerSettlement.net_payable),
                                else_=Decimal("0.00"),
                            )
                        ),
                        Decimal("0.00"),
                    ),
                )
            )
        ).one()
        settle_gross, settle_net, settle_done = (
            Decimal(settle_row[0]),
            Decimal(settle_row[1]),
            Decimal(settle_row[2]),
        )

        del_row = (
            await self.db.execute(
                select(
                    func.count(Delivery.id),
                    func.coalesce(
                        func.sum(
                            case(
                                (Delivery.status.notin_(["DELIVERED", "CANCELLED", "FAILED"]), 1),
                                else_=0,
                            )
                        ),
                        0,
                    ),
                    func.coalesce(
                        func.sum(case((Delivery.status == "DELIVERED", 1), else_=0)),
                        0,
                    ),
                    func.avg(Delivery.estimated_distance_m),
                )
            )
        ).one()
        total_deliveries = int(del_row[0] or 0)
        active_dels = int(del_row[1] or 0)
        delivered_cnt = int(del_row[2] or 0)
        avg_dist = int(round(float(del_row[3]))) if del_row[3] is not None else 0

        verified_pod_count = int(
            (
                await self.db.scalar(
                    select(func.count(ProofOfDelivery.id)).where(
                        ProofOfDelivery.verified_at.is_not(None)
                    )
                )
            )
            or 0
        )

        return AdminReportsSummaryOut(
            orders=OrdersReportOut(
                total_orders=total_orders,
                pending_review=status_counts.get("PENDING_REVIEW", 0),
                awaiting_pharmacist=status_counts.get("AWAITING_PHARMACIST", 0),
                approved=status_counts.get("APPROVED", 0),
                processing=status_counts.get("PROCESSING", 0),
                partially_fulfilled=status_counts.get("PARTIALLY_FULFILLED", 0),
                out_for_delivery=status_counts.get("OUT_FOR_DELIVERY", 0),
                completed=status_counts.get("COMPLETED", 0),
                cancelled=status_counts.get("CANCELLED", 0),
                refunded=status_counts.get("REFUNDED", 0),
            ),
            revenue=RevenueReportOut(
                gross_order_value=gross_value,
                captured_revenue=captured_total,
                cod_captured=cod_captured,
                online_captured=online_captured,
                refund_pending_amount=refund_pending_amt,
                refunded_amount=refunded_amt,
            ),
            top_medicines=top_meds,
            inventory=InventoryReportOut(
                hub_batches=hub_batches,
                hub_total_units=hub_total_units,
                hub_reserved_units=hub_reserved_units,
                hub_available_units=hub_available_units,
                low_stock_medicines=len(alerts.low_stock),
                expiring_within_30d_batches=len(alerts.expiring_soon),
                expired_batches_with_stock=len(alerts.expired_with_stock),
            ),
            partner_sourcing=PartnerSourcingReportOut(
                total_requests=total_proc,
                accepted_or_reserved=(
                    proc_counts.get("ACCEPTED", 0)
                    + proc_counts.get("STOCK_RESERVED", 0)
                    + proc_counts.get("READY_FOR_PICKUP", 0)
                    + proc_counts.get("PICKED_UP", 0)
                ),
                rejected=proc_counts.get("REJECTED", 0),
                completed=proc_counts.get("COMPLETED", 0),
                settlements_gross=settle_gross,
                settlements_net_payable=settle_net,
                settlements_settled=settle_done,
            ),
            delivery_performance=DeliveryPerformanceReportOut(
                total_deliveries=total_deliveries,
                active_deliveries=active_dels,
                delivered_count=delivered_cnt,
                otp_verified_count=verified_pod_count,
                avg_estimated_distance_m=avg_dist,
            ),
            cancellations=CancellationsReportOut(
                cancelled_or_rejected_orders=(
                    status_counts.get("CANCELLED", 0) + status_counts.get("REJECTED", 0)
                ),
                refund_pending_orders=status_counts.get("REFUND_PENDING", 0),
                refunded_orders=status_counts.get("REFUNDED", 0),
                recent_reasons=cancel_reasons,
            ),
        )
