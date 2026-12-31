"""Business logic for partner sourcing requests, acceptance/rejection, and handover guardrails."""

from datetime import timedelta
from decimal import Decimal
import secrets
import uuid

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit import record_audit_log
from app.core.database import utc_now
from app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
)
from app.core.permissions import CurrentPrincipal
from app.modules.fulfilment.models import Fulfilment, FulfilmentItem
from app.modules.fulfilment.state_machine import (
    FulfilmentStatus,
    assert_fulfilment_transition,
)
from app.modules.medicines.models import Medicine
from app.modules.orders.models import Order, OrderItem
from app.modules.partners.models import PartnerPharmacy
from app.modules.partners.service import PartnerService
from app.modules.procurement.models import (
    ProcurementEvent,
    ProcurementItem,
    ProcurementRequest,
)
from app.modules.procurement.schemas import (
    AdminCreateProcurementRequest,
    PartnerAcceptRequest,
    PartnerRejectRequest,
    ProcurementEventOut,
    ProcurementItemOut,
    ProcurementRequestOut,
)
from app.modules.procurement.state_machine import (
    ProcurementStatus,
    assert_procurement_transition,
)


def _gen_code(prefix: str) -> str:
    return f"{prefix}-{secrets.token_hex(3).upper()}"


class ProcurementService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.partner_service = PartnerService(db)

    async def _load_request(self, request_id: uuid.UUID) -> ProcurementRequest | None:
        await self.db.flush()
        stmt = (
            select(ProcurementRequest)
            .options(
                selectinload(ProcurementRequest.items),
                selectinload(ProcurementRequest.events),
            )
            .where(ProcurementRequest.id == request_id)
            .execution_options(populate_existing=True)
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def _to_out(self, req: ProcurementRequest) -> ProcurementRequestOut:
        ful = (
            await self.db.execute(
                select(Fulfilment).where(Fulfilment.id == req.fulfilment_id)
            )
        ).scalar_one()
        partner = (
            await self.db.execute(
                select(PartnerPharmacy).where(
                    PartnerPharmacy.id == req.partner_pharmacy_id
                )
            )
        ).scalar_one_or_none()

        med_ids = [i.medicine_id for i in req.items]
        med_rows = (
            await self.db.execute(select(Medicine).where(Medicine.id.in_(med_ids)))
        ).scalars().all()
        med_map = {m.id: m for m in med_rows}

        return ProcurementRequestOut(
            id=req.id,
            request_code=req.request_code,
            fulfilment_id=req.fulfilment_id,
            order_id=req.order_id,
            partner_pharmacy_id=req.partner_pharmacy_id,
            partner_pharmacy_name=partner.pharmacy_name if partner else None,
            fulfilment_status=ful.status,
            has_authorized_delivery=(ful.authorized_delivery_id is not None),
            status=req.status,
            expires_at=req.expires_at,
            partner_remarks=req.partner_remarks,
            responded_at=req.responded_at,
            items=[
                ProcurementItemOut(
                    id=item.id,
                    order_item_id=item.order_item_id,
                    medicine_id=item.medicine_id,
                    medicine_name=(
                        med_map[item.medicine_id].brand_name
                        if item.medicine_id in med_map
                        else "Medicine"
                    ),
                    strength=(
                        med_map[item.medicine_id].strength
                        if item.medicine_id in med_map
                        else ""
                    ),
                    requested_qty=item.requested_qty,
                    confirmed_qty=item.confirmed_qty,
                    confirmed_unit_price=item.confirmed_unit_price,
                )
                for item in req.items
            ],
            events=[ProcurementEventOut.model_validate(e) for e in req.events],
            created_at=req.created_at,
            updated_at=req.updated_at,
        )

    async def create_sourcing_request_in_tx(
        self,
        *,
        admin_user_id: uuid.UUID,
        order: Order,
        partner: PartnerPharmacy,
        fulfilment: Fulfilment,
        items: list[tuple[OrderItem, int]],
        expires_in_minutes: int = 30,
    ) -> ProcurementRequest:
        """Create a SENT_TO_PARTNER request without reserving stock yet."""
        if partner.verification_status != "APPROVED":
            raise ConflictError("Cannot send sourcing request to an unverified partner.")

        req = ProcurementRequest(
            request_code=_gen_code("PR"),
            fulfilment_id=fulfilment.id,
            order_id=order.id,
            partner_pharmacy_id=partner.id,
            requested_by_admin_id=admin_user_id,
            status=ProcurementStatus.SENT_TO_PARTNER.value,
            expires_at=utc_now() + timedelta(minutes=expires_in_minutes),
        )
        for oi, qty in items:
            req.items.append(
                ProcurementItem(
                    order_item_id=oi.id,
                    medicine_id=oi.medicine_id,
                    requested_qty=qty,
                )
            )
        req.events.append(
            ProcurementEvent(
                event_type="PARTNER_REQUEST_CREATED",
                actor_user_id=admin_user_id,
                metadata_json={"partner_id": str(partner.id), "item_count": len(items)},
            )
        )
        self.db.add(req)
        await self.db.flush()
        from app.modules.notifications.service import NotificationService

        await NotificationService(self.db).create_in_tx(
            user_id=partner.owner_user_id,
            title="New Sourcing Request",
            body=f"{req.request_code} for {order.order_number} needs stock confirmation.",
            category="PROCUREMENT",
            reference_type="procurement_request",
            reference_id=req.id,
        )
        return req

    async def admin_create_manual_request(
        self, admin: CurrentPrincipal, payload: AdminCreateProcurementRequest
    ) -> ProcurementRequestOut:
        order = (
            await self.db.execute(
                select(Order)
                .options(selectinload(Order.items))
                .where(Order.id == payload.order_id)
            )
        ).scalar_one_or_none()
        if order is None:
            raise NotFoundError("Order not found.")
        if order.status not in {"APPROVED", "PROCESSING", "PARTIALLY_FULFILLED"}:
            raise ConflictError(
                f"Order must be APPROVED or PROCESSING before partner sourcing (current: {order.status})."
            )

        partner = (
            await self.db.execute(
                select(PartnerPharmacy).where(
                    PartnerPharmacy.id == payload.partner_pharmacy_id
                )
            )
        ).scalar_one_or_none()
        if partner is None:
            raise NotFoundError("Partner pharmacy not found.")
        if partner.verification_status != "APPROVED":
            raise ConflictError("Partner pharmacy is not APPROVED.")

        loc = await self.partner_service.ensure_partner_location(partner)
        oi_map = {oi.id: oi for oi in order.items}
        req_pairs: list[tuple[OrderItem, int]] = []
        subtotal = Decimal("0.00")

        ful = Fulfilment(
            package_code=_gen_code("PKG"),
            order_id=order.id,
            source_type="PARTNER",
            inventory_location_id=loc.id,
            partner_pharmacy_id=partner.id,
            status=FulfilmentStatus.AWAITING_PARTNER_CONFIRMATION.value,
        )
        for item_in in payload.items:
            oi = oi_map.get(item_in.order_item_id)
            if oi is None:
                raise NotFoundError(f"Order item {item_in.order_item_id} not in order.")
            req_pairs.append((oi, item_in.requested_qty))
            subtotal += oi.unit_price * item_in.requested_qty
            ful.items.append(
                FulfilmentItem(
                    order_item_id=oi.id,
                    medicine_id=oi.medicine_id,
                    quantity=item_in.requested_qty,
                    unit_price=oi.unit_price,
                )
            )
        ful.package_subtotal = subtotal
        self.db.add(ful)
        await self.db.flush()

        req = await self.create_sourcing_request_in_tx(
            admin_user_id=admin.user_id,
            order=order,
            partner=partner,
            fulfilment=ful,
            items=req_pairs,
            expires_in_minutes=payload.expires_in_minutes,
        )
        await record_audit_log(
            self.db,
            actor_user_id=admin.user_id,
            actor_role=admin.active_role.value,
            action="PROCUREMENT_REQUEST_CREATED",
            resource_type="procurement_request",
            resource_id=str(req.id),
            after_state={"request_code": req.request_code, "partner_id": str(partner.id)},
        )
        await self.db.commit()
        from app.modules.deliveries.ws import ws_hub

        await ws_hub.broadcast(
            f"partner:{partner.id}",
            "PARTNER_REQUEST_CREATED",
            {
                "request_id": str(req.id),
                "request_code": req.request_code,
                "order_id": str(order.id),
                "fulfilment_id": str(ful.id),
            },
        )
        loaded = await self._load_request(req.id)
        return await self._to_out(loaded or req)

    async def expire_overdue_requests_in_tx(self) -> int:
        """Expire unanswered SENT_TO_PARTNER procurement requests past expires_at."""
        now = utc_now()
        overdue = list(
            (
                await self.db.execute(
                    select(ProcurementRequest)
                    .where(
                        ProcurementRequest.status == ProcurementStatus.SENT_TO_PARTNER.value,
                        ProcurementRequest.expires_at <= now,
                    )
                    .with_for_update()
                )
            )
            .scalars()
            .all()
        )
        if not overdue:
            return 0

        from app.modules.notifications.service import NotificationService

        for req in overdue:
            req.status = ProcurementStatus.EXPIRED.value
            ful = (
                await self.db.execute(
                    select(Fulfilment).where(Fulfilment.id == req.fulfilment_id).with_for_update()
                )
            ).scalar_one_or_none()
            if ful is not None and ful.status == FulfilmentStatus.AWAITING_PARTNER_CONFIRMATION.value:
                ful.status = FulfilmentStatus.STOCK_CHECK.value
                ful.failure_reason = f"Procurement request {req.request_code} expired."
            order = (
                await self.db.execute(
                    select(Order).where(Order.id == req.order_id).with_for_update()
                )
            ).scalar_one_or_none()
            if order is not None:
                order.needs_intervention = True
                order.intervention_reason = (
                    f"Partner request {req.request_code} expired without response."
                )
            self.db.add(
                ProcurementEvent(
                    procurement_request_id=req.id,
                    event_type="PROCUREMENT_EXPIRED",
                    actor_user_id=None,
                    metadata_json={"expired_at": now.isoformat()},
                )
            )
            await NotificationService(self.db).notify_admins_in_tx(
                title="Partner Request Expired",
                body=f"{req.request_code} expired without partner response.",
                category="PROCUREMENT",
                reference_type="order",
                reference_id=req.order_id,
            )
        await self.db.flush()
        return len(overdue)

    async def list_partner_requests(
        self, principal: CurrentPrincipal, *, status: str | None = None
    ) -> list[ProcurementRequestOut]:
        partner = await self.partner_service.get_partner_for_user(principal.user_id)
        if await self.expire_overdue_requests_in_tx() > 0:
            await self.db.commit()
        stmt = (
            select(ProcurementRequest)
            .options(
                selectinload(ProcurementRequest.items),
                selectinload(ProcurementRequest.events),
            )
            .where(ProcurementRequest.partner_pharmacy_id == partner.id)
            .order_by(desc(ProcurementRequest.created_at))
        )
        if status:
            stmt = stmt.where(ProcurementRequest.status == status.upper())
        rows = (await self.db.execute(stmt)).scalars().all()
        return [await self._to_out(r) for r in rows]

    async def _require_owned_request(
        self, principal: CurrentPrincipal, request_id: uuid.UUID
    ) -> tuple[PartnerPharmacy, ProcurementRequest, Fulfilment]:
        partner = await self.partner_service.get_partner_for_user(
            principal.user_id, require_approved=True
        )
        req = await self._load_request(request_id)
        if req is None:
            raise NotFoundError("Procurement request not found.")
        if req.partner_pharmacy_id != partner.id:
            raise AuthorizationError("This sourcing request belongs to another partner.")
        ful = (
            await self.db.execute(
                select(Fulfilment).where(Fulfilment.id == req.fulfilment_id)
            )
        ).scalar_one()
        return partner, req, ful

    async def accept_request(
        self,
        principal: CurrentPrincipal,
        request_id: uuid.UUID,
        payload: PartnerAcceptRequest,
    ) -> ProcurementRequestOut:
        from app.modules.inventory.service import InventoryService

        await InventoryService(self.db).expire_stale_reservations_in_tx()
        partner, req, ful = await self._require_owned_request(principal, request_id)
        now = utc_now()
        exp = req.expires_at
        if exp is not None:
            from datetime import timezone

            exp_utc = exp.replace(tzinfo=timezone.utc) if exp.tzinfo is None else exp.astimezone(timezone.utc)
            if exp_utc <= now:
                await self.expire_overdue_requests_in_tx()
                await self.db.commit()
                raise ConflictError("This procurement request has expired.")

        assert_procurement_transition(req.status, ProcurementStatus.ACCEPTED)
        assert_fulfilment_transition(ful.status, FulfilmentStatus.STOCK_RESERVED)

        items_by_id = {i.id: i for i in req.items}
        conf_by_id = {c.procurement_item_id: c for c in payload.items}
        if set(items_by_id.keys()) != set(conf_by_id.keys()):
            raise ConflictError(
                "Partner confirmation must include every item in the sourcing request."
            )

        package_subtotal = Decimal("0.00")
        for pid, item in items_by_id.items():
            conf = conf_by_id[pid]
            if conf.confirmed_qty < item.requested_qty:
                raise ConflictError(
                    "Confirmed quantity cannot be less than requested quantity; reject if short on stock."
                )
            item.confirmed_qty = conf.confirmed_qty
            item.confirmed_unit_price = conf.confirmed_unit_price
            package_subtotal += conf.confirmed_unit_price * conf.confirmed_qty

            reservations = await self.partner_service.reserve_partner_stock_in_tx(
                partner_pharmacy_id=partner.id,
                medicine_id=item.medicine_id,
                quantity=conf.confirmed_qty,
                order_id=req.order_id,
                order_item_id=item.order_item_id,
                fulfilment_id=ful.id,
                actor_user_id=principal.user_id,
            )
            if reservations and item.batch_id is None:
                item.batch_id = reservations[0].batch_id

        req.status = ProcurementStatus.STOCK_RESERVED.value
        req.partner_remarks = payload.remarks.strip() if payload.remarks else None
        req.responded_at = utc_now()
        ful.status = FulfilmentStatus.STOCK_RESERVED.value
        ful.package_subtotal = package_subtotal

        self.db.add(
            ProcurementEvent(
                procurement_request_id=req.id,
                event_type="PARTNER_REQUEST_ACCEPTED",
                actor_user_id=principal.user_id,
                metadata_json={"subtotal": str(package_subtotal)},
            )
        )
        await record_audit_log(
            self.db,
            actor_user_id=principal.user_id,
            actor_role=principal.active_role.value,
            action="PARTNER_REQUEST_ACCEPTED",
            resource_type="procurement_request",
            resource_id=str(req.id),
            after_state={"status": req.status, "fulfilment_id": str(ful.id)},
        )
        await self.db.flush()
        from app.modules.fulfilment.service import FulfilmentService

        await FulfilmentService(self.db).sync_order_status_from_fulfilments_in_tx(
            req.order_id, actor_user_id=principal.user_id
        )
        await self.db.commit()
        from app.modules.deliveries.ws import ws_hub

        ev_data = {
            "request_id": str(req.id),
            "request_code": req.request_code,
            "order_id": str(req.order_id),
            "fulfilment_id": str(ful.id),
            "partner_pharmacy_id": str(partner.id),
        }
        await ws_hub.broadcast("admin:ops", "PARTNER_REQUEST_ACCEPTED", ev_data)
        await ws_hub.broadcast(f"order:{req.order_id}", "PARTNER_REQUEST_ACCEPTED", ev_data)
        loaded = await self._load_request(req.id)
        return await self._to_out(loaded or req)

    async def reject_request(
        self,
        principal: CurrentPrincipal,
        request_id: uuid.UUID,
        payload: PartnerRejectRequest,
    ) -> ProcurementRequestOut:
        partner, req, ful = await self._require_owned_request(principal, request_id)
        assert_procurement_transition(req.status, ProcurementStatus.REJECTED)
        assert_fulfilment_transition(ful.status, FulfilmentStatus.STOCK_CHECK)

        req.status = ProcurementStatus.REJECTED.value
        req.partner_remarks = payload.reason.strip()
        req.responded_at = utc_now()
        ful.status = FulfilmentStatus.STOCK_CHECK.value
        ful.failure_reason = f"Partner rejected: {req.partner_remarks}"

        order = (
            await self.db.execute(select(Order).where(Order.id == req.order_id))
        ).scalar_one_or_none()
        if order is not None:
            order.needs_intervention = True
            order.intervention_reason = (
                f"{partner.pharmacy_name} rejected {req.request_code}: {req.partner_remarks}"
            )

        from app.modules.notifications.service import NotificationService

        await NotificationService(self.db).notify_admins_in_tx(
            title="Partner Rejected Sourcing Request",
            body=f"{partner.pharmacy_name} rejected {req.request_code}: {req.partner_remarks}",
            category="PROCUREMENT",
            reference_type="order",
            reference_id=req.order_id,
        )

        # Zero stock reserved on rejection!
        self.db.add(
            ProcurementEvent(
                procurement_request_id=req.id,
                event_type="PARTNER_REQUEST_REJECTED",
                actor_user_id=principal.user_id,
                metadata_json={"reason": req.partner_remarks},
            )
        )
        await record_audit_log(
            self.db,
            actor_user_id=principal.user_id,
            actor_role=principal.active_role.value,
            action="PARTNER_REQUEST_REJECTED",
            resource_type="procurement_request",
            resource_id=str(req.id),
            after_state={"status": req.status, "reason": req.partner_remarks},
        )
        await self.db.commit()
        from app.modules.deliveries.ws import ws_hub

        await ws_hub.broadcast(
            "admin:ops",
            "PARTNER_REQUEST_REJECTED",
            {
                "request_id": str(req.id),
                "request_code": req.request_code,
                "order_id": str(req.order_id),
                "fulfilment_id": str(ful.id),
                "partner_pharmacy_id": str(partner.id),
                "reason": req.partner_remarks,
            },
        )
        loaded = await self._load_request(req.id)
        return await self._to_out(loaded or req)

    async def mark_preparing(
        self, principal: CurrentPrincipal, request_id: uuid.UUID
    ) -> ProcurementRequestOut:
        _partner, req, ful = await self._require_owned_request(principal, request_id)
        if req.status != ProcurementStatus.STOCK_RESERVED.value:
            raise ConflictError("Request must have STOCK_RESERVED before preparing.")
        assert_fulfilment_transition(ful.status, FulfilmentStatus.PREPARING)
        ful.status = FulfilmentStatus.PREPARING.value
        self.db.add(
            ProcurementEvent(
                procurement_request_id=req.id,
                event_type="PACKAGE_PREPARING",
                actor_user_id=principal.user_id,
                metadata_json={},
            )
        )
        await self.db.commit()
        loaded = await self._load_request(req.id)
        return await self._to_out(loaded or req)

    async def mark_ready_for_pickup(
        self, principal: CurrentPrincipal, request_id: uuid.UUID
    ) -> ProcurementRequestOut:
        _partner, req, ful = await self._require_owned_request(principal, request_id)
        assert_procurement_transition(req.status, ProcurementStatus.READY_FOR_PICKUP)
        assert_fulfilment_transition(ful.status, FulfilmentStatus.READY_FOR_PICKUP)

        req.status = ProcurementStatus.READY_FOR_PICKUP.value
        ful.status = FulfilmentStatus.READY_FOR_PICKUP.value
        self.db.add(
            ProcurementEvent(
                procurement_request_id=req.id,
                event_type="READY_FOR_PICKUP",
                actor_user_id=principal.user_id,
                metadata_json={},
            )
        )
        await self.db.commit()
        loaded = await self._load_request(req.id)
        return await self._to_out(loaded or req)

    async def confirm_handover(
        self, principal: CurrentPrincipal, request_id: uuid.UUID
    ) -> ProcurementRequestOut:
        _partner, req, ful = await self._require_owned_request(principal, request_id)
        if ful.authorized_delivery_id is None:
            raise ConflictError(
                "A package must not be handed over without an authorized pickup assignment."
            )

        assert_procurement_transition(req.status, ProcurementStatus.PICKED_UP)
        assert_fulfilment_transition(ful.status, FulfilmentStatus.PICKED_UP)

        await self.partner_service.commit_partner_handover_in_tx(
            fulfilment_id=ful.id,
            actor_user_id=principal.user_id,
        )

        req.status = ProcurementStatus.PICKED_UP.value
        ful.status = FulfilmentStatus.PICKED_UP.value
        self.db.add(
            ProcurementEvent(
                procurement_request_id=req.id,
                event_type="PHYSICAL_HANDOVER_CONFIRMED",
                actor_user_id=principal.user_id,
                metadata_json={"authorized_delivery_id": str(ful.authorized_delivery_id)},
            )
        )
        await record_audit_log(
            self.db,
            actor_user_id=principal.user_id,
            actor_role=principal.active_role.value,
            action="PARTNER_HANDOVER_CONFIRMED",
            resource_type="procurement_request",
            resource_id=str(req.id),
            after_state={"authorized_delivery_id": str(ful.authorized_delivery_id)},
        )
        await self.db.flush()
        from app.modules.fulfilment.service import FulfilmentService

        await FulfilmentService(self.db).sync_order_status_from_fulfilments_in_tx(
            req.order_id, actor_user_id=principal.user_id
        )
        await self.db.commit()
        loaded = await self._load_request(req.id)
        return await self._to_out(loaded or req)
