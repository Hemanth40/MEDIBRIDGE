"""Payments, HMAC-signed idempotent webhooks, refunds, and partner settlement service."""

from decimal import Decimal, ROUND_HALF_UP
import hashlib
import hmac
import json
import secrets
import uuid

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit import record_audit_log
from app.core.config import get_settings
from app.core.database import utc_now
from app.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    MediBridgeError,
    NotFoundError,
)
from app.core.permissions import CurrentPrincipal, RoleCode
from app.modules.customers.models import CustomerProfile
from app.modules.fulfilment.models import Fulfilment
from app.modules.notifications.service import NotificationService
from app.modules.orders.models import Order
from app.modules.orders.state_machine import OrderStatus, assert_order_transition
from app.modules.partners.models import PartnerPharmacy
from app.modules.payments.models import (
    PartnerSettlement,
    Payment,
    PaymentTransaction,
    Refund,
)
from app.modules.payments.schemas import (
    AdminProcessRefundRequest,
    OrderBillingOut,
    PartnerSettlementOut,
    PaymentOut,
    RefundOut,
    SimulatePaymentRequest,
    UpdateSettlementStatusRequest,
    WebhookResultOut,
)
from app.modules.procurement.models import ProcurementRequest

PLATFORM_COMMISSION_RATE = Decimal("0.05")
TWO_PLACES = Decimal("0.01")


def _money(val: Decimal) -> Decimal:
    return val.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def compute_webhook_signature(raw_body: bytes) -> str:
    """Compute HMAC-SHA256 hex signature using server-side payment webhook secret."""
    secret = get_settings().payment_webhook_secret.encode("utf-8")
    return hmac.new(secret, raw_body, hashlib.sha256).hexdigest()


class PaymentService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _require_order_with_auth(
        self, principal: CurrentPrincipal, order_id: uuid.UUID
    ) -> Order:
        order = (
            await self.db.execute(select(Order).where(Order.id == order_id))
        ).scalar_one_or_none()
        if order is None:
            raise NotFoundError("Order not found.")
        if RoleCode.ADMIN_PHARMACIST not in principal.roles:
            profile = (
                await self.db.execute(
                    select(CustomerProfile).where(
                        CustomerProfile.user_id == principal.user_id
                    )
                )
            ).scalar_one_or_none()
            if profile is None or order.customer_id != profile.id:
                raise AuthorizationError("Not authorized to access billing for this order.")
        return order

    async def _get_customer_user_id(self, customer_id: uuid.UUID) -> uuid.UUID | None:
        return await self.db.scalar(
            select(CustomerProfile.user_id).where(CustomerProfile.id == customer_id)
        )

    async def _serialize_refunds(self, refunds: list[Refund]) -> list[RefundOut]:
        if not refunds:
            return []
        order_ids = list({r.order_id for r in refunds})
        orders = {
            o.id: o
            for o in (
                await self.db.execute(select(Order).where(Order.id.in_(order_ids)))
            )
            .scalars()
            .all()
        }
        return [
            RefundOut(
                id=r.id,
                payment_id=r.payment_id,
                order_id=r.order_id,
                order_number=orders[r.order_id].order_number if r.order_id in orders else None,
                amount=r.amount,
                reason=r.reason,
                status=r.status,
                external_refund_ref=r.external_refund_ref,
                processed_at=r.processed_at,
                created_at=r.created_at,
            )
            for r in refunds
        ]

    async def get_order_billing(
        self, principal: CurrentPrincipal, order_id: uuid.UUID
    ) -> OrderBillingOut:
        order = await self._require_order_with_auth(principal, order_id)
        payments = list(
            (
                await self.db.execute(
                    select(Payment)
                    .options(selectinload(Payment.transactions))
                    .where(Payment.order_id == order.id)
                    .order_by(desc(Payment.created_at))
                )
            )
            .scalars()
            .all()
        )
        refunds = list(
            (
                await self.db.execute(
                    select(Refund)
                    .where(Refund.order_id == order.id)
                    .order_by(desc(Refund.created_at))
                )
            )
            .scalars()
            .all()
        )
        return OrderBillingOut(
            order_id=order.id,
            order_number=order.order_number,
            payment_method=order.payment_method,
            payment_status=order.payment_status,
            total_amount=order.total_amount,
            payments=[PaymentOut.model_validate(p) for p in payments],
            refunds=await self._serialize_refunds(refunds),
        )

    async def initiate_payment(
        self,
        principal: CurrentPrincipal,
        order_id: uuid.UUID,
        idempotency_key: str,
    ) -> PaymentOut:
        order = await self._require_order_with_auth(principal, order_id)
        if order.status in {
            OrderStatus.CANCELLED.value,
            OrderStatus.REJECTED.value,
            OrderStatus.REFUND_PENDING.value,
            OrderStatus.REFUNDED.value,
        }:
            raise ConflictError(f"Cannot initiate payment for order in {order.status} status.")

        existing_key = (
            await self.db.execute(
                select(Payment)
                .options(selectinload(Payment.transactions))
                .where(Payment.idempotency_key == idempotency_key)
            )
        ).scalar_one_or_none()
        if existing_key is not None:
            if existing_key.order_id != order.id:
                raise ConflictError("Idempotency key already bound to another order.")
            return PaymentOut.model_validate(existing_key)

        if order.payment_status == "CAPTURED":
            raise ConflictError("Payment for this order is already captured.")

        payment = Payment(
            order_id=order.id,
            idempotency_key=idempotency_key,
            method=order.payment_method,
            amount=order.total_amount,
            currency="INR",
            status="PENDING",
            gateway_order_ref=f"GW-ORD-{secrets.token_hex(4).upper()}",
        )
        self.db.add(payment)
        await self.db.flush()

        self.db.add(
            PaymentTransaction(
                payment_id=payment.id,
                tx_type="CHARGE",
                status="PENDING",
                amount=payment.amount,
                signature_verified=False,
                raw_payload_json={"method": order.payment_method},
            )
        )
        await self.db.commit()
        loaded = (
            await self.db.execute(
                select(Payment)
                .options(selectinload(Payment.transactions))
                .where(Payment.id == payment.id)
            )
        ).scalar_one()
        return PaymentOut.model_validate(loaded)

    async def simulate_payment_success(
        self,
        principal: CurrentPrincipal,
        order_id: uuid.UUID,
        payload: SimulatePaymentRequest,
    ) -> PaymentOut:
        order = await self._require_order_with_auth(principal, order_id)
        if order.status in {
            OrderStatus.CANCELLED.value,
            OrderStatus.REJECTED.value,
            OrderStatus.REFUND_PENDING.value,
            OrderStatus.REFUNDED.value,
        }:
            raise ConflictError(f"Cannot pay for order in {order.status} status.")

        idem_key = payload.idempotency_key or f"sim-{order.id}"
        existing = (
            await self.db.execute(
                select(Payment)
                .options(selectinload(Payment.transactions))
                .where(Payment.idempotency_key == idem_key)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if existing is not None:
            if existing.order_id != order.id:
                raise ConflictError("Idempotency key belongs to another order.")
            if existing.status == "CAPTURED":
                return PaymentOut.model_validate(existing)

        if order.payment_status == "CAPTURED":
            raise ConflictError("Payment for this order is already captured.")

        if existing is None:
            existing = Payment(
                order_id=order.id,
                idempotency_key=idem_key,
                method=order.payment_method,
                amount=order.total_amount,
                currency="INR",
                status="CAPTURED",
                gateway_order_ref=f"SIM-ORD-{secrets.token_hex(4).upper()}",
            )
            self.db.add(existing)
            await self.db.flush()
        else:
            existing.status = "CAPTURED"

        order.payment_status = "CAPTURED"
        self.db.add(
            PaymentTransaction(
                payment_id=existing.id,
                tx_type="CAPTURE",
                status="CAPTURED",
                amount=existing.amount,
                signature_verified=True,
                raw_payload_json={"mode": "SIMULATED"},
            )
        )

        cust_uid = await self._get_customer_user_id(order.customer_id)
        if cust_uid is not None:
            await NotificationService(self.db).create_in_tx(
                user_id=cust_uid,
                title="Payment Confirmed",
                body=f"Payment of ₹{existing.amount} captured for {order.order_number}.",
                category="PAYMENT",
                reference_type="order",
                reference_id=order.id,
            )

        await record_audit_log(
            self.db,
            actor_user_id=principal.user_id,
            actor_role=principal.active_role.value,
            action="PAYMENT_SIMULATED_CAPTURED",
            resource_type="payment",
            resource_id=str(existing.id),
            after_state={"order_id": str(order.id), "amount": str(existing.amount)},
        )
        await self.db.commit()
        loaded = (
            await self.db.execute(
                select(Payment)
                .options(selectinload(Payment.transactions))
                .where(Payment.id == existing.id)
                .execution_options(populate_existing=True)
            )
        ).scalar_one()
        return PaymentOut.model_validate(loaded)

    async def handle_webhook(
        self,
        *,
        provider: str,
        raw_body: bytes,
        signature_header: str | None,
    ) -> WebhookResultOut:
        """Validate HMAC signature strictly and process webhook events idempotently."""
        if not signature_header:
            raise AuthenticationError("Missing webhook signature header.")

        expected_sig = compute_webhook_signature(raw_body)
        if not hmac.compare_digest(signature_header.strip().lower(), expected_sig.lower()):
            raise AuthenticationError("Invalid webhook signature.")

        try:
            body = json.loads(raw_body.decode("utf-8"))
        except Exception as exc:
            raise MediBridgeError("Invalid JSON webhook payload.", status_code=422) from exc

        event_id = str(body.get("event_id") or "").strip()
        event_type = str(body.get("event_type") or "").strip().lower()
        if not event_id or not event_type:
            raise MediBridgeError(
                "Webhook requires non-empty event_id and event_type.", status_code=422
            )

        # Strict idempotency: duplicate external_event_id never duplicates transaction or capture!
        existing_tx = (
            await self.db.execute(
                select(PaymentTransaction)
                .where(PaymentTransaction.external_event_id == event_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if existing_tx is not None:
            existing_pay = (
                await self.db.execute(
                    select(Payment).where(Payment.id == existing_tx.payment_id)
                )
            ).scalar_one_or_none()
            return WebhookResultOut(
                processed=False,
                duplicate=True,
                event_id=event_id,
                payment_id=existing_tx.payment_id,
                payment_status=existing_pay.status if existing_pay else existing_tx.status,
            )

        payment: Payment | None = None
        gw_ref = body.get("gateway_order_ref")
        raw_order_id = body.get("order_id")
        if gw_ref:
            payment = (
                await self.db.execute(
                    select(Payment)
                    .where(Payment.gateway_order_ref == str(gw_ref))
                    .with_for_update()
                )
            ).scalar_one_or_none()

        order: Order | None = None
        if payment is None and raw_order_id:
            order_uuid = uuid.UUID(str(raw_order_id))
            order = (
                await self.db.execute(
                    select(Order).where(Order.id == order_uuid).with_for_update()
                )
            ).scalar_one_or_none()
            if order is not None:
                payment = (
                    await self.db.execute(
                        select(Payment)
                        .where(Payment.order_id == order.id)
                        .order_by(desc(Payment.created_at))
                        .with_for_update()
                    )
                ).scalars().first()
                if payment is None:
                    payment = Payment(
                        order_id=order.id,
                        idempotency_key=f"wh-{order.id}",
                        method=order.payment_method,
                        amount=order.total_amount,
                        currency="INR",
                        status="PENDING",
                        gateway_order_ref=str(gw_ref) if gw_ref else None,
                    )
                    self.db.add(payment)
                    await self.db.flush()

        if payment is None:
            raise NotFoundError("Target payment or order for webhook was not found.")

        if order is None:
            order = (
                await self.db.execute(
                    select(Order).where(Order.id == payment.order_id).with_for_update()
                )
            ).scalar_one()

        if body.get("amount") is not None:
            wh_amt = _money(Decimal(str(body["amount"])))
            if wh_amt != _money(payment.amount):
                raise MediBridgeError(
                    f"Webhook amount mismatch ({wh_amt} != {payment.amount}).",
                    status_code=422,
                    error_code="WEBHOOK_AMOUNT_MISMATCH",
                )

        if event_type in {"payment.captured", "payment.succeeded"}:
            if payment.status == "PENDING":
                payment.status = "CAPTURED"
            if order.payment_status != "CAPTURED" and order.payment_status not in {
                "REFUND_PENDING",
                "REFUNDED",
            }:
                order.payment_status = "CAPTURED"
            tx_status = "CAPTURED"
            cust_uid = await self._get_customer_user_id(order.customer_id)
            if cust_uid is not None:
                await NotificationService(self.db).create_in_tx(
                    user_id=cust_uid,
                    title="Payment Received",
                    body=f"Payment of ₹{payment.amount} verified via {provider}.",
                    category="PAYMENT",
                    reference_type="order",
                    reference_id=order.id,
                )
        elif event_type == "payment.failed":
            if payment.status == "PENDING":
                payment.status = "FAILED"
                order.payment_status = "FAILED"
            tx_status = "FAILED"
        else:
            tx_status = event_type[:24].upper()

        self.db.add(
            PaymentTransaction(
                payment_id=payment.id,
                external_event_id=event_id,
                tx_type="WEBHOOK",
                status=tx_status,
                amount=payment.amount,
                signature_verified=True,
                raw_payload_json=body,
            )
        )
        await record_audit_log(
            self.db,
            actor_user_id=None,
            actor_role="WEBHOOK",
            action="PAYMENT_WEBHOOK_PROCESSED",
            resource_type="payment",
            resource_id=str(payment.id),
            after_state={
                "provider": provider,
                "event_id": event_id,
                "event_type": event_type,
                "payment_status": payment.status,
            },
        )
        await self.db.commit()
        return WebhookResultOut(
            processed=True,
            duplicate=False,
            event_id=event_id,
            payment_id=payment.id,
            payment_status=payment.status,
        )

    async def record_cod_collection_in_tx(
        self, *, order: Order, actor_user_id: uuid.UUID | None
    ) -> None:
        """Record COD capture cleanly when final delivery completes."""
        if order.payment_method != "COD" or order.payment_status == "CAPTURED":
            return

        idem = f"cod-{order.id}"
        payment = (
            await self.db.execute(
                select(Payment).where(Payment.idempotency_key == idem)
            )
        ).scalar_one_or_none()
        if payment is None:
            payment = Payment(
                order_id=order.id,
                idempotency_key=idem,
                method="COD",
                amount=order.total_amount,
                currency="INR",
                status="CAPTURED",
                gateway_order_ref=None,
            )
            self.db.add(payment)
            await self.db.flush()
            self.db.add(
                PaymentTransaction(
                    payment_id=payment.id,
                    tx_type="COD_COLLECTION",
                    status="CAPTURED",
                    amount=order.total_amount,
                    signature_verified=True,
                    raw_payload_json={"collected_by": str(actor_user_id) if actor_user_id else None},
                )
            )
        else:
            payment.status = "CAPTURED"
        order.payment_status = "CAPTURED"
        await self.db.flush()

    async def initiate_refund_in_tx(
        self,
        *,
        order: Order,
        actor_user_id: uuid.UUID | None,
        reason: str,
        refund_amount: Decimal | None = None,
    ) -> Refund | None:
        """Create pending refund record when a captured order is cancelled/rejected."""
        if order.payment_status != "CAPTURED":
            return None

        existing = (
            await self.db.execute(select(Refund).where(Refund.order_id == order.id))
        ).scalar_one_or_none()
        if existing is not None:
            return existing

        payment = (
            await self.db.execute(
                select(Payment)
                .where(Payment.order_id == order.id, Payment.status == "CAPTURED")
                .order_by(desc(Payment.created_at))
            )
        ).scalars().first()
        if payment is None:
            return None

        amount_to_refund = (
            payment.amount
            if refund_amount is None
            else max(Decimal("0.00"), min(payment.amount, _money(refund_amount)))
        )
        if amount_to_refund <= Decimal("0.00"):
            return None

        payment.status = "REFUND_PENDING"
        order.payment_status = "REFUND_PENDING"
        refund = Refund(
            payment_id=payment.id,
            order_id=order.id,
            amount=amount_to_refund,
            reason=reason,
            status="PENDING",
            initiated_by=actor_user_id,
        )
        self.db.add(refund)
        await self.db.flush()

        cust_uid = await self._get_customer_user_id(order.customer_id)
        if cust_uid is not None:
            await NotificationService(self.db).create_in_tx(
                user_id=cust_uid,
                title="Refund Initiated",
                body=f"Refund of ₹{refund.amount} initiated for {order.order_number}.",
                category="REFUND",
                reference_type="order",
                reference_id=order.id,
            )
        await NotificationService(self.db).notify_admins_in_tx(
            title="Refund Pending Processing",
            body=f"{order.order_number} requires ₹{refund.amount} refund processing.",
            category="REFUND",
            reference_type="refund",
            reference_id=refund.id,
        )
        return refund

    async def list_admin_refunds(self) -> list[RefundOut]:
        rows = list(
            (await self.db.execute(select(Refund).order_by(desc(Refund.created_at))))
            .scalars()
            .all()
        )
        return await self._serialize_refunds(rows)

    async def admin_process_refund(
        self,
        admin: CurrentPrincipal,
        refund_id: uuid.UUID,
        payload: AdminProcessRefundRequest,
    ) -> RefundOut:
        refund = (
            await self.db.execute(
                select(Refund).where(Refund.id == refund_id).with_for_update()
            )
        ).scalar_one_or_none()
        if refund is None:
            raise NotFoundError("Refund record not found.")
        if refund.status == "PROCESSED":
            raise ConflictError("Refund is already processed.")

        payment = (
            await self.db.execute(
                select(Payment).where(Payment.id == refund.payment_id).with_for_update()
            )
        ).scalar_one()
        order = (
            await self.db.execute(
                select(Order).where(Order.id == refund.order_id).with_for_update()
            )
        ).scalar_one()

        now = utc_now()
        refund.status = "PROCESSED"
        refund.processed_at = now
        refund.external_refund_ref = (
            payload.external_refund_ref.strip()
            if payload.external_refund_ref
            else f"REF-{secrets.token_hex(4).upper()}"
        )
        payment.status = "REFUNDED"
        order.payment_status = "REFUNDED"
        if order.status == OrderStatus.REFUND_PENDING.value:
            assert_order_transition(order.status, OrderStatus.REFUNDED)
            order.status = OrderStatus.REFUNDED.value

        cust_uid = await self._get_customer_user_id(order.customer_id)
        if cust_uid is not None:
            await NotificationService(self.db).create_in_tx(
                user_id=cust_uid,
                title="Refund Completed",
                body=f"Refund of ₹{refund.amount} processed ({refund.external_refund_ref}).",
                category="REFUND",
                reference_type="order",
                reference_id=order.id,
            )
        await record_audit_log(
            self.db,
            actor_user_id=admin.user_id,
            actor_role=admin.active_role.value,
            action="REFUND_PROCESSED",
            resource_type="refund",
            resource_id=str(refund.id),
            after_state={"ref": refund.external_refund_ref, "order_status": order.status},
        )
        await self.db.commit()
        return (await self._serialize_refunds([refund]))[0]

    async def accrue_partner_settlement_in_tx(
        self,
        *,
        fulfilment: Fulfilment,
    ) -> PartnerSettlement | None:
        """Create immutable partner payout record when a PARTNER package is delivered."""
        if fulfilment.source_type != "PARTNER" or fulfilment.partner_pharmacy_id is None:
            return None

        existing = (
            await self.db.execute(
                select(PartnerSettlement).where(
                    PartnerSettlement.fulfilment_id == fulfilment.id
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            return existing

        proc = (
            await self.db.execute(
                select(ProcurementRequest)
                .where(ProcurementRequest.fulfilment_id == fulfilment.id)
                .order_by(desc(ProcurementRequest.created_at))
            )
        ).scalars().first()
        if proc is None:
            return None

        gross = _money(fulfilment.package_subtotal)
        commission = _money(gross * PLATFORM_COMMISSION_RATE)
        net = _money(gross - commission)

        settlement = PartnerSettlement(
            partner_pharmacy_id=fulfilment.partner_pharmacy_id,
            fulfilment_id=fulfilment.id,
            procurement_request_id=proc.id,
            gross_amount=gross,
            commission_amount=commission,
            net_payable=net,
            status="PENDING",
        )
        self.db.add(settlement)
        await self.db.flush()

        partner = (
            await self.db.execute(
                select(PartnerPharmacy).where(
                    PartnerPharmacy.id == fulfilment.partner_pharmacy_id
                )
            )
        ).scalar_one_or_none()
        if partner is not None:
            await NotificationService(self.db).create_in_tx(
                user_id=partner.owner_user_id,
                title="Settlement Accrued",
                body=f"Package {fulfilment.package_code} delivered. Net payout ₹{net} pending settlement.",
                category="SETTLEMENT",
                reference_type="fulfilment",
                reference_id=fulfilment.id,
            )
        return settlement

    async def _serialize_settlements(
        self, rows: list[PartnerSettlement]
    ) -> list[PartnerSettlementOut]:
        if not rows:
            return []
        pids = list({r.partner_pharmacy_id for r in rows})
        fids = list({r.fulfilment_id for r in rows})

        partners = {
            p.id: p
            for p in (
                await self.db.execute(
                    select(PartnerPharmacy).where(PartnerPharmacy.id.in_(pids))
                )
            )
            .scalars()
            .all()
        }
        fuls = {
            f.id: f
            for f in (
                await self.db.execute(select(Fulfilment).where(Fulfilment.id.in_(fids)))
            )
            .scalars()
            .all()
        }
        oids = list({f.order_id for f in fuls.values()})
        orders = (
            {
                o.id: o
                for o in (
                    await self.db.execute(select(Order).where(Order.id.in_(oids)))
                )
                .scalars()
                .all()
            }
            if oids
            else {}
        )

        out: list[PartnerSettlementOut] = []
        for r in rows:
            p = partners.get(r.partner_pharmacy_id)
            f = fuls.get(r.fulfilment_id)
            o = orders.get(f.order_id) if f else None
            out.append(
                PartnerSettlementOut(
                    id=r.id,
                    partner_pharmacy_id=r.partner_pharmacy_id,
                    partner_pharmacy_name=p.pharmacy_name if p else None,
                    fulfilment_id=r.fulfilment_id,
                    package_code=f.package_code if f else None,
                    order_id=f.order_id if f else None,
                    order_number=o.order_number if o else None,
                    procurement_request_id=r.procurement_request_id,
                    gross_amount=r.gross_amount,
                    commission_amount=r.commission_amount,
                    net_payable=r.net_payable,
                    status=r.status,
                    settled_at=r.settled_at,
                    created_at=r.created_at,
                )
            )
        return out

    async def list_admin_settlements(self) -> list[PartnerSettlementOut]:
        rows = list(
            (
                await self.db.execute(
                    select(PartnerSettlement).order_by(desc(PartnerSettlement.created_at))
                )
            )
            .scalars()
            .all()
        )
        return await self._serialize_settlements(rows)

    async def list_partner_settlements(
        self, principal: CurrentPrincipal
    ) -> list[PartnerSettlementOut]:
        partner = (
            await self.db.execute(
                select(PartnerPharmacy).where(
                    PartnerPharmacy.owner_user_id == principal.user_id
                )
            )
        ).scalar_one_or_none()
        if partner is None:
            raise NotFoundError("Partner pharmacy profile not found.")
        rows = list(
            (
                await self.db.execute(
                    select(PartnerSettlement)
                    .where(PartnerSettlement.partner_pharmacy_id == partner.id)
                    .order_by(desc(PartnerSettlement.created_at))
                )
            )
            .scalars()
            .all()
        )
        return await self._serialize_settlements(rows)

    async def update_settlement_status(
        self,
        admin: CurrentPrincipal,
        settlement_id: uuid.UUID,
        payload: UpdateSettlementStatusRequest,
    ) -> PartnerSettlementOut:
        row = (
            await self.db.execute(
                select(PartnerSettlement)
                .where(PartnerSettlement.id == settlement_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if row is None:
            raise NotFoundError("Settlement record not found.")
        if row.status == "SETTLED":
            raise ConflictError("Settlement is already marked SETTLED.")

        before = {"status": row.status}
        row.status = payload.status
        if payload.status == "SETTLED":
            row.settled_at = utc_now()
            partner = (
                await self.db.execute(
                    select(PartnerPharmacy).where(
                        PartnerPharmacy.id == row.partner_pharmacy_id
                    )
                )
            ).scalar_one_or_none()
            if partner is not None:
                await NotificationService(self.db).create_in_tx(
                    user_id=partner.owner_user_id,
                    title="Partner Payout Settled",
                    body=f"Settlement payout of ₹{row.net_payable} has been settled.",
                    category="SETTLEMENT",
                    reference_type="settlement",
                    reference_id=row.id,
                )

        await record_audit_log(
            self.db,
            actor_user_id=admin.user_id,
            actor_role=admin.active_role.value,
            action="PARTNER_SETTLEMENT_UPDATED",
            resource_type="partner_settlement",
            resource_id=str(row.id),
            before_state=before,
            after_state={"status": row.status},
        )
        await self.db.commit()
        return (await self._serialize_settlements([row]))[0]
