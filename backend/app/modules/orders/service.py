"""Business logic for cart pricing, checkout order creation, cancellation, and review."""

from decimal import Decimal, ROUND_HALF_UP
import secrets
import uuid

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit import (
    RX_WAIVER_SETTING_KEY,
    ApplicationSetting,
    is_rx_waiver_enabled,
    record_audit_log,
)
from app.core.config import get_settings
from app.core.database import utc_now
from app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
)
from app.core.permissions import CurrentPrincipal, RoleCode
from app.modules.customers.models import CustomerProfile
from app.modules.orders.models import Cart, CartItem, Order, OrderItem
from app.modules.orders.repository import OrderRepository
from app.modules.orders.schemas import (
    AdminOrderDecisionRequest,
    CartItemAddRequest,
    CartItemOut,
    CartItemUpdateRequest,
    CartOut,
    CheckoutRequest,
    OrderCancelRequest,
    OrderItemOut,
    OrderOut,
    OrderPolicyOut,
    OrderPolicyUpdateRequest,
)
from app.modules.orders.state_machine import OrderStatus, assert_order_transition
from app.modules.prescriptions.models import Prescription, PrescriptionItem
from app.modules.prescriptions.state_machine import validate_rx_item_coverage

FREE_DELIVERY_THRESHOLD = Decimal("299.00")
STANDARD_DELIVERY_FEE = Decimal("30.00")
TWO_PLACES = Decimal("0.01")


def _money(value: Decimal) -> Decimal:
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def _generate_order_number() -> str:
    yr = utc_now().year
    suffix = secrets.token_hex(3).upper()
    return f"MB-{yr}-{suffix}"


class OrderService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = OrderRepository(db)

    async def _require_customer_profile(self, user_id: uuid.UUID) -> CustomerProfile:
        profile = await self.repo.get_customer_profile(user_id)
        if profile is None:
            profile = CustomerProfile(user_id=user_id)
            self.db.add(profile)
            await self.db.flush()
        return profile

    async def _build_cart_out(self, cart: Cart) -> CartOut:
        med_ids = [item.medicine_id for item in cart.items]
        med_map = await self.repo.get_medicines_map(med_ids)

        out_items: list[CartItemOut] = []
        subtotal = Decimal("0.00")
        requires_rx = False
        total_units = 0

        for ci in cart.items:
            med = med_map.get(ci.medicine_id)
            if med is None:
                continue
            unit_price = _money(med.selling_price)
            line_total = _money(unit_price * ci.quantity)
            subtotal += line_total
            total_units += ci.quantity
            if med.rx_required:
                requires_rx = True
            primary_img = next((img.image_url for img in med.images if img.is_primary), None)
            if primary_img is None and med.images:
                primary_img = med.images[0].image_url

            out_items.append(
                CartItemOut(
                    id=ci.id,
                    medicine_id=med.id,
                    brand_name=med.brand_name,
                    generic_name=med.generic_name,
                    strength=med.strength,
                    dosage_form=med.dosage_form,
                    pack_size=med.pack_size,
                    rx_required=med.rx_required,
                    unit_price=unit_price,
                    quantity=ci.quantity,
                    line_total=line_total,
                    image_url=primary_img,
                )
            )

        subtotal = _money(subtotal)
        delivery_fee = (
            Decimal("0.00")
            if not out_items or subtotal >= FREE_DELIVERY_THRESHOLD
            else STANDARD_DELIVERY_FEE
        )
        total = _money(subtotal + delivery_fee)

        return CartOut(
            id=cart.id,
            items=out_items,
            item_count=total_units,
            requires_prescription=requires_rx,
            subtotal_amount=subtotal,
            delivery_fee=delivery_fee,
            total_amount=total,
            free_delivery_threshold=FREE_DELIVERY_THRESHOLD,
        )

    async def get_cart(self, principal: CurrentPrincipal) -> CartOut:
        profile = await self._require_customer_profile(principal.user_id)
        cart = await self.repo.get_or_create_cart(profile.id)
        await self.db.commit()
        return await self._build_cart_out(cart)

    async def add_cart_item(
        self, principal: CurrentPrincipal, payload: CartItemAddRequest
    ) -> CartOut:
        med = await self.repo.get_medicine(payload.medicine_id)
        if med is None or not med.is_active:
            raise NotFoundError("Medicine not found or currently unavailable.")

        profile = await self._require_customer_profile(principal.user_id)
        cart = await self.repo.get_or_create_cart(profile.id)

        existing = next(
            (i for i in cart.items if i.medicine_id == payload.medicine_id), None
        )
        if existing is not None:
            new_qty = existing.quantity + payload.quantity
            if new_qty > 50:
                raise ConflictError("Maximum 50 units per medicine allowed in cart.")
            existing.quantity = new_qty
        else:
            cart.items.append(
                CartItem(
                    cart_id=cart.id,
                    medicine_id=med.id,
                    quantity=payload.quantity,
                )
            )
        cart.updated_at = utc_now()
        await self.db.commit()
        refreshed = await self.repo.get_or_create_cart(profile.id)
        return await self._build_cart_out(refreshed)

    async def update_cart_item(
        self,
        principal: CurrentPrincipal,
        item_id: uuid.UUID,
        payload: CartItemUpdateRequest,
    ) -> CartOut:
        profile = await self._require_customer_profile(principal.user_id)
        cart = await self.repo.get_or_create_cart(profile.id)
        item = await self.repo.get_cart_item(cart.id, item_id)
        if item is None:
            raise NotFoundError("Cart item not found.")

        item.quantity = payload.quantity
        cart.updated_at = utc_now()
        await self.db.commit()
        refreshed = await self.repo.get_or_create_cart(profile.id)
        return await self._build_cart_out(refreshed)

    async def remove_cart_item(
        self, principal: CurrentPrincipal, item_id: uuid.UUID
    ) -> CartOut:
        profile = await self._require_customer_profile(principal.user_id)
        cart = await self.repo.get_or_create_cart(profile.id)
        item = await self.repo.get_cart_item(cart.id, item_id)
        if item is None:
            raise NotFoundError("Cart item not found.")

        await self.db.delete(item)
        cart.updated_at = utc_now()
        await self.db.commit()
        refreshed = await self.repo.get_or_create_cart(profile.id)
        return await self._build_cart_out(refreshed)

    async def checkout(
        self, principal: CurrentPrincipal, payload: CheckoutRequest
    ) -> OrderOut:
        profile = await self._require_customer_profile(principal.user_id)
        address = await self.repo.get_customer_address(
            profile.id, payload.delivery_address_id
        )
        if address is None:
            raise NotFoundError("Selected delivery address not found.")

        cart = await self.repo.get_or_create_cart(profile.id)
        if not cart.items:
            raise ConflictError("Your cart is empty.")

        med_map = await self.repo.get_medicines_map([i.medicine_id for i in cart.items])
        subtotal = Decimal("0.00")
        requires_rx = False
        required_rx_items: list[tuple[uuid.UUID, int]] = []
        order_items: list[OrderItem] = []

        for ci in cart.items:
            med = med_map.get(ci.medicine_id)
            if med is None or not med.is_active:
                raise ConflictError(
                    "One or more medicines in your cart are no longer active. Please review your cart."
                )
            unit_price = _money(med.selling_price)
            line_total = _money(unit_price * ci.quantity)
            subtotal += line_total
            if med.rx_required:
                requires_rx = True
                required_rx_items.append((med.id, ci.quantity))
            order_items.append(
                OrderItem(
                    medicine_id=med.id,
                    medicine_name_snapshot=med.brand_name,
                    strength_snapshot=med.strength,
                    dosage_form_snapshot=med.dosage_form,
                    rx_required_snapshot=med.rx_required,
                    unit_price=unit_price,
                    quantity=ci.quantity,
                    line_total=line_total,
                )
            )

        linked_rx: Prescription | None = None
        if payload.prescription_id is not None:
            linked_rx = await self._validate_linked_rx(
                rx_id=payload.prescription_id,
                customer_id=profile.id,
                required_rx_items=required_rx_items,
            )

        subtotal = _money(subtotal)
        delivery_fee = (
            Decimal("0.00")
            if subtotal >= FREE_DELIVERY_THRESHOLD
            else STANDARD_DELIVERY_FEE
        )
        total = _money(subtotal + delivery_fee)

        rx_waiver_active = await is_rx_waiver_enabled(self.db)
        initial_status = (
            OrderStatus.APPROVED.value
            if (requires_rx and linked_rx is not None and linked_rx.status == "APPROVED")
            else OrderStatus.AWAITING_PHARMACIST.value
            if (requires_rx and (linked_rx is not None or not rx_waiver_active))
            else OrderStatus.PENDING_REVIEW.value
        )

        order = Order(
            order_number=_generate_order_number(),
            customer_id=profile.id,
            delivery_address_id=address.id,
            prescription_id=payload.prescription_id,
            handover_mode=payload.handover_mode,
            meet_latitude=payload.meet_latitude,
            meet_longitude=payload.meet_longitude,
            meet_landmark=payload.meet_landmark.strip() if payload.meet_landmark else None,
            status=initial_status,
            requires_prescription=requires_rx,
            payment_method=payload.payment_method,
            payment_status="PENDING",
            subtotal_amount=subtotal,
            delivery_fee=delivery_fee,
            discount_amount=Decimal("0.00"),
            total_amount=total,
            items=order_items,
        )
        self.db.add(order)
        cart.items.clear()
        await self.db.flush()

        from app.modules.deliveries.ws import ws_hub
        from app.modules.notifications.service import NotificationService

        await NotificationService(self.db).notify_admins_in_tx(
            title="New Order Placed",
            body=f"{order.order_number} (₹{total}) placed in {order.status} state.",
            category="ORDER",
            reference_type="order",
            reference_id=order.id,
        )

        await record_audit_log(
            self.db,
            actor_user_id=principal.user_id,
            actor_role=principal.active_role.value,
            action="ORDER_CREATED",
            resource_type="order",
            resource_id=str(order.id),
            after_state={
                "order_number": order.order_number,
                "status": order.status,
                "requires_prescription": requires_rx,
                "total_amount": str(total),
            },
        )
        await self.db.commit()
        await ws_hub.broadcast(
            "admin:ops",
            "ORDER_CREATED",
            {"order_id": str(order.id), "order_number": order.order_number, "status": order.status},
        )
        created = await self.repo.get_order(order.id)
        return await self._to_order_out(created or order)

    async def _validate_linked_rx(
        self,
        *,
        rx_id: uuid.UUID,
        customer_id: uuid.UUID,
        required_rx_items: list[tuple[uuid.UUID, int]],
        current_order_id: uuid.UUID | None = None,
    ) -> Prescription:
        linked_rx = (
            await self.db.execute(
                select(Prescription)
                .options(selectinload(Prescription.items))
                .where(Prescription.id == rx_id)
            )
        ).scalar_one_or_none()
        if linked_rx is None:
            raise NotFoundError("Linked prescription not found.")
        if linked_rx.customer_id != customer_id:
            raise AuthorizationError("You cannot attach another customer's prescription.")
        if linked_rx.status in {"REJECTED", "CLARIFICATION_REQUIRED", "FAILED"}:
            raise ConflictError(
                f"Cannot attach prescription in {linked_rx.status} status. Upload a valid prescription instead."
            )

        # Always prevent active order replay on any attached prescription
        stmt_reuse = select(Order.id).where(
            Order.prescription_id == linked_rx.id,
            Order.status.notin_(["CANCELLED", "REJECTED", "REFUNDED"]),
        )
        if current_order_id is not None:
            stmt_reuse = stmt_reuse.where(Order.id != current_order_id)
        existing_order = (await self.db.execute(stmt_reuse)).scalar_one_or_none()
        if existing_order is not None:
            raise ConflictError(
                "This prescription has already been linked to another active order."
            )

        if linked_rx.status == "APPROVED" and required_rx_items:
            validate_rx_item_coverage(linked_rx, required_rx_items)
        return linked_rx

    async def _to_order_out_list(self, orders: list[Order]) -> list[OrderOut]:
        if not orders:
            return []
        from app.modules.fulfilment.service import FulfilmentService

        ful_map = await FulfilmentService(self.db).serialize_fulfilments_for_orders(
            [o.id for o in orders]
        )
        return [
            OrderOut(
                id=o.id,
                order_number=o.order_number,
                customer_id=o.customer_id,
                delivery_address_id=o.delivery_address_id,
                prescription_id=o.prescription_id,
                handover_mode=o.handover_mode,
                meet_latitude=o.meet_latitude,
                meet_longitude=o.meet_longitude,
                meet_landmark=o.meet_landmark,
                status=o.status,
                requires_prescription=o.requires_prescription,
                payment_method=o.payment_method,
                payment_status=o.payment_status,
                subtotal_amount=o.subtotal_amount,
                delivery_fee=o.delivery_fee,
                discount_amount=o.discount_amount,
                total_amount=o.total_amount,
                needs_intervention=o.needs_intervention,
                intervention_reason=o.intervention_reason,
                cancellation_reason=o.cancellation_reason,
                items=[OrderItemOut.model_validate(i) for i in o.items],
                fulfilments=ful_map.get(o.id, []),
                created_at=o.created_at,
                updated_at=o.updated_at,
            )
            for o in orders
        ]

    async def _to_order_out(self, order: Order) -> OrderOut:
        return (await self._to_order_out_list([order]))[0]

    async def list_my_orders(
        self, principal: CurrentPrincipal, *, limit: int = 100
    ) -> list[OrderOut]:
        profile = await self._require_customer_profile(principal.user_id)
        orders = await self.repo.list_customer_orders(profile.id)
        return await self._to_order_out_list(orders[:limit])

    async def get_order(
        self, principal: CurrentPrincipal, order_id: uuid.UUID
    ) -> OrderOut:
        order = await self.repo.get_order(order_id)
        if order is None:
            raise NotFoundError("Order not found.")
        if RoleCode.ADMIN_PHARMACIST not in principal.roles:
            profile = await self._require_customer_profile(principal.user_id)
            if order.customer_id != profile.id:
                raise AuthorizationError("You are not authorized to view this order.")
        return await self._to_order_out(order)

    async def cancel_order(
        self,
        principal: CurrentPrincipal,
        order_id: uuid.UUID,
        payload: OrderCancelRequest,
    ) -> OrderOut:
        order = await self.repo.get_order(order_id)
        if order is None:
            raise NotFoundError("Order not found.")

        is_admin = RoleCode.ADMIN_PHARMACIST in principal.roles
        if not is_admin:
            profile = await self._require_customer_profile(principal.user_id)
            if order.customer_id != profile.id:
                raise AuthorizationError("You are not authorized to cancel this order.")

        before = {"status": order.status}
        assert_order_transition(order.status, OrderStatus.CANCELLED)

        from app.modules.deliveries.models import (
            Delivery,
            DeliveryAssignment,
            DeliveryEvent,
        )
        from app.modules.deliveries.state_machine import DeliveryStatus
        from app.modules.deliveries.ws import active_track_cache, ws_hub
        from app.modules.fulfilment.models import Fulfilment
        from app.modules.fulfilment.state_machine import FulfilmentStatus
        from app.modules.inventory.service import InventoryService
        from app.modules.notifications.service import NotificationService
        from app.modules.payments.service import PaymentService
        from app.modules.procurement.models import ProcurementEvent, ProcurementRequest
        from app.modules.procurement.state_machine import ProcurementStatus

        fuls = (
            await self.db.execute(
                select(Fulfilment).where(Fulfilment.order_id == order.id)
            )
        ).scalars().all()
        dels = (
            await self.db.execute(
                select(Delivery)
                .options(selectinload(Delivery.assignments))
                .where(Delivery.order_id == order.id)
            )
        ).scalars().all()

        if any(
            f.status
            in {
                FulfilmentStatus.PICKED_UP.value,
                FulfilmentStatus.OUT_FOR_DELIVERY.value,
            }
            for f in fuls
        ) or any(
            d.status
            in {
                DeliveryStatus.PICKED_UP.value,
                DeliveryStatus.IN_TRANSIT.value,
                DeliveryStatus.ARRIVED_AT_CUSTOMER.value,
                DeliveryStatus.AWAITING_POD.value,
            }
            for d in dels
        ):
            raise ConflictError(
                "Cannot cancel order while a package is already picked up or out for delivery."
            )

        order.status = OrderStatus.CANCELLED.value
        order.needs_intervention = False
        order.intervention_reason = None
        order.cancellation_reason = payload.reason.strip()
        order.cancelled_by = principal.user_id

        await InventoryService(self.db).release_order_reservations_in_tx(
            order_id=order.id,
            actor_user_id=principal.user_id,
            reason=f"Order cancelled: {order.cancellation_reason}",
        )

        # Cancel non-terminal packages and compute delivered portion (if partial)
        delivered_subtotal = Decimal("0.00")
        for f in fuls:
            if f.status == FulfilmentStatus.DELIVERED.value:
                delivered_subtotal += f.package_subtotal
            elif f.status in {
                FulfilmentStatus.CREATED.value,
                FulfilmentStatus.STOCK_CHECK.value,
                FulfilmentStatus.AWAITING_PARTNER_CONFIRMATION.value,
                FulfilmentStatus.STOCK_RESERVED.value,
                FulfilmentStatus.PREPARING.value,
                FulfilmentStatus.READY_FOR_PICKUP.value,
            }:
                f.status = FulfilmentStatus.CANCELLED.value
                f.failure_reason = f"Order cancelled: {order.cancellation_reason}"
                f.authorized_delivery_id = None

        proc_reqs = (
            await self.db.execute(
                select(ProcurementRequest).where(
                    ProcurementRequest.order_id == order.id,
                    ProcurementRequest.status.in_(
                        [
                            ProcurementStatus.CREATED.value,
                            ProcurementStatus.SENT_TO_PARTNER.value,
                            ProcurementStatus.STOCK_RESERVED.value,
                            ProcurementStatus.READY_FOR_PICKUP.value,
                        ]
                    ),
                )
            )
        ).scalars().all()
        for pr in proc_reqs:
            pr.status = ProcurementStatus.CANCELLED.value
            self.db.add(
                ProcurementEvent(
                    procurement_request_id=pr.id,
                    event_type="PROCUREMENT_CANCELLED",
                    actor_user_id=principal.user_id,
                    metadata_json={"reason": order.cancellation_reason},
                )
            )

        refund_target = (
            max(Decimal("0.00"), order.total_amount - delivered_subtotal)
            if delivered_subtotal > Decimal("0.00")
            else None
        )
        created_refund = await PaymentService(self.db).initiate_refund_in_tx(
            order=order,
            actor_user_id=principal.user_id,
            reason=f"Order cancelled: {order.cancellation_reason}",
            refund_amount=refund_target,
        )
        if created_refund is not None:
            assert_order_transition(order.status, OrderStatus.REFUND_PENDING)
            order.status = OrderStatus.REFUND_PENDING.value

        cust_uid = await self.db.scalar(
            select(CustomerProfile.user_id).where(CustomerProfile.id == order.customer_id)
        )
        if cust_uid is not None:
            await NotificationService(self.db).create_in_tx(
                user_id=cust_uid,
                title="Order Cancelled",
                body=f"{order.order_number} was cancelled ({order.cancellation_reason}).",
                category="ORDER",
                reference_type="order",
                reference_id=order.id,
            )

        cancelled_delivery_payloads: list[tuple[uuid.UUID | None, dict[str, str]]] = []
        for d in dels:
            if d.status in {
                DeliveryStatus.ASSIGNED.value,
                DeliveryStatus.ACCEPTED.value,
                DeliveryStatus.ARRIVED_AT_PICKUP.value,
            }:
                d.status = DeliveryStatus.CANCELLED.value
                for assign in d.assignments:
                    if assign.status in {"OFFERED", "ACCEPTED"}:
                        assign.status = "CANCELLED"
                self.db.add(
                    DeliveryEvent(
                        delivery_id=d.id,
                        event_type="DELIVERY_CANCELLED",
                        actor_user_id=principal.user_id,
                        metadata_json={"reason": order.cancellation_reason},
                    )
                )
                active_track_cache.clear(d.id)
                cancelled_delivery_payloads.append(
                    (
                        d.delivery_partner_id,
                        {
                            "delivery_id": str(d.id),
                            "order_id": str(order.id),
                            "fulfilment_id": str(d.fulfilment_id),
                        },
                    )
                )

        await record_audit_log(
            self.db,
            actor_user_id=principal.user_id,
            actor_role=principal.active_role.value,
            action="ORDER_CANCELLED",
            resource_type="order",
            resource_id=str(order.id),
            before_state=before,
            after_state={"status": order.status, "reason": order.cancellation_reason},
        )
        await self.db.commit()

        await ws_hub.broadcast(
            "admin:ops",
            "ORDER_CANCELLED",
            {"order_id": str(order.id), "status": order.status},
        )
        await ws_hub.broadcast(
            f"order:{order.id}",
            "ORDER_CANCELLED",
            {"order_id": str(order.id), "status": order.status},
        )
        for pid in {f.partner_pharmacy_id for f in fuls if f.partner_pharmacy_id is not None}:
            await ws_hub.broadcast(
                f"partner:{pid}",
                "ORDER_CANCELLED",
                {"order_id": str(order.id), "status": order.status},
            )
        for drv_id, pl in cancelled_delivery_payloads:
            await ws_hub.broadcast(f"order:{order.id}", "DELIVERY_CANCELLED", pl)
            await ws_hub.broadcast("admin:ops", "DELIVERY_CANCELLED", pl)
            if drv_id is not None:
                await ws_hub.broadcast(f"delivery:{drv_id}", "DELIVERY_CANCELLED", pl)

        refreshed = await self.repo.get_order(order.id)
        return await self._to_order_out(refreshed or order)

    async def list_admin_orders(
        self, *, status: str | None = None, limit: int = 100
    ) -> list[OrderOut]:
        orders = await self.repo.list_all_orders(status=status)
        return await self._to_order_out_list(orders[:limit])

    async def admin_review_order(
        self,
        admin: CurrentPrincipal,
        order_id: uuid.UUID,
        payload: AdminOrderDecisionRequest,
    ) -> OrderOut:
        order = await self.repo.get_order(order_id)
        if order is None:
            raise NotFoundError("Order not found.")

        target = OrderStatus(payload.decision)
        rx_waiver_used = False
        if target == OrderStatus.APPROVED and order.requires_prescription:
            if order.prescription_id is None:
                if not await is_rx_waiver_enabled(self.db):
                    raise ConflictError(
                        "Orders containing Rx medicines require an uploaded and approved prescription."
                    )
                rx_waiver_used = True
            else:
                rx = (
                    await self.db.execute(
                        select(Prescription).where(Prescription.id == order.prescription_id)
                    )
                ).scalar_one_or_none()
                if rx is None or rx.status != "APPROVED":
                    raise ConflictError(
                        "Linked prescription must be APPROVED by a pharmacist before approving this order."
                    )

        before = {"status": order.status}
        assert_order_transition(order.status, target)
        order.status = target.value
        if target == OrderStatus.REJECTED and payload.remarks:
            order.cancellation_reason = payload.remarks.strip()

        from app.modules.notifications.service import NotificationService
        from app.modules.payments.service import PaymentService

        if target == OrderStatus.REJECTED and order.payment_status == "CAPTURED":
            await PaymentService(self.db).initiate_refund_in_tx(
                order=order,
                actor_user_id=admin.user_id,
                reason=f"Order rejected: {order.cancellation_reason or 'Rejected by pharmacist'}",
            )
            assert_order_transition(order.status, OrderStatus.REFUND_PENDING)
            order.status = OrderStatus.REFUND_PENDING.value

        cust_uid = await self.db.scalar(
            select(CustomerProfile.user_id).where(CustomerProfile.id == order.customer_id)
        )
        if cust_uid is not None:
            await NotificationService(self.db).create_in_tx(
                user_id=cust_uid,
                title=f"Order {target.value.title()}",
                body=f"{order.order_number} status updated to {order.status}.",
                category="ORDER",
                reference_type="order",
                reference_id=order.id,
            )

        await record_audit_log(
            self.db,
            actor_user_id=admin.user_id,
            actor_role=admin.active_role.value,
            action=f"ORDER_{target.value}",
            resource_type="order",
            resource_id=str(order.id),
            before_state=before,
            after_state={
                "status": order.status,
                "remarks": payload.remarks,
                **({"rx_waiver_used": True} if rx_waiver_used else {}),
            },
        )
        await self.db.commit()
        refreshed = await self.repo.get_order(order.id)
        return await self._to_order_out(refreshed or order)

    async def get_order_policy(self) -> OrderPolicyOut:
        cfg = get_settings()
        return OrderPolicyOut(
            allow_orders_without_prescription=await is_rx_waiver_enabled(self.db),
            testing_mode=not cfg.is_production,
        )

    async def update_order_policy(
        self,
        admin: CurrentPrincipal,
        payload: OrderPolicyUpdateRequest,
    ) -> OrderPolicyOut:
        cfg = get_settings()
        if cfg.is_production:
            raise ConflictError(
                "Orders without prescription cannot be enabled in production environments."
            )
        row = (
            await self.db.execute(
                select(ApplicationSetting).where(
                    ApplicationSetting.key == RX_WAIVER_SETTING_KEY
                )
            )
        ).scalar_one_or_none()
        before = dict(row.value_json) if row is not None else {"enabled": False}
        after = {"enabled": payload.allow_orders_without_prescription}
        if row is None:
            row = ApplicationSetting(
                key=RX_WAIVER_SETTING_KEY,
                value_json=after,
                description="Allow ordering Rx-classified medicines without linking a prescription during non-production testing.",
                updated_by=admin.user_id,
            )
            self.db.add(row)
        else:
            row.value_json = after
            row.updated_by = admin.user_id

        await record_audit_log(
            self.db,
            actor_user_id=admin.user_id,
            actor_role=admin.active_role.value,
            action="ORDER_POLICY_UPDATED",
            resource_type="application_setting",
            resource_id=RX_WAIVER_SETTING_KEY,
            before_state=before,
            after_state=after,
        )
        await self.db.commit()
        return OrderPolicyOut(
            allow_orders_without_prescription=payload.allow_orders_without_prescription,
            testing_mode=not cfg.is_production,
        )

    async def attach_prescription(
        self,
        principal: CurrentPrincipal,
        order_id: uuid.UUID,
        prescription_id: uuid.UUID,
    ) -> OrderOut:
        profile = await self._require_customer_profile(principal.user_id)
        order = await self.repo.get_order(order_id)
        if order is None:
            raise NotFoundError("Order not found.")
        if order.customer_id != profile.id:
            raise AuthorizationError("You are not authorized to modify this order.")
        if order.status not in {
            OrderStatus.PENDING_REVIEW.value,
            OrderStatus.AWAITING_PHARMACIST.value,
        }:
            raise ConflictError("Prescription cannot be attached in the order's current status.")

        required_rx_items = [
            (it.medicine_id, it.quantity) for it in order.items if it.rx_required_snapshot
        ]
        rx = await self._validate_linked_rx(
            rx_id=prescription_id,
            customer_id=profile.id,
            required_rx_items=required_rx_items,
            current_order_id=order.id,
        )

        order.prescription_id = rx.id
        if rx.status == "APPROVED" and order.status == OrderStatus.AWAITING_PHARMACIST.value:
            order.status = OrderStatus.APPROVED.value

        await record_audit_log(
            self.db,
            actor_user_id=principal.user_id,
            actor_role=principal.active_role.value,
            action="ORDER_PRESCRIPTION_ATTACHED",
            resource_type="order",
            resource_id=str(order.id),
            after_state={"prescription_id": str(rx.id), "order_status": order.status},
        )
        await self.db.commit()
        refreshed = await self.repo.get_order(order.id)
        return await self._to_order_out(refreshed or order)
