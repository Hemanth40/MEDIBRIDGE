"""Multi-source fulfilment engine: Hub-first FEFO allocation, partner ranking, split packages, and parent sync."""

from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import math
import secrets
import uuid

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit import is_rx_waiver_enabled, record_audit_log
from app.core.database import utc_now
from app.core.exceptions import AuthorizationError, ConflictError, NotFoundError
from app.core.permissions import CurrentPrincipal, RoleCode
from app.modules.customers.models import CustomerAddress, CustomerProfile
from app.modules.fulfilment.models import Fulfilment, FulfilmentItem
from app.modules.fulfilment.schemas import (
    AllocationLinePlanOut,
    AllocationPlanOut,
    FulfilmentItemOut,
    FulfilmentOut,
    FulfilmentProcurementSummaryOut,
    HubAdvanceRequest,
    OrderAllocateRequest,
    OrderAllocationResultOut,
    PartnerCandidateItemQuoteOut,
    PartnerCandidateOut,
    ReassignPartnerRequest,
)
from app.modules.fulfilment.state_machine import (
    FulfilmentStatus,
    assert_fulfilment_transition,
)
from app.modules.inventory.models import (
    HubInventory,
    InventoryLocation,
    MedicineBatch,
)
from app.modules.inventory.repository import InventoryRepository
from app.modules.inventory.service import InventoryService
from app.modules.medicines.models import Medicine
from app.modules.orders.models import Order, OrderItem
from app.modules.orders.state_machine import (
    ALLOWED_ORDER_TRANSITIONS,
    OrderStatus,
    assert_order_transition,
)
from app.modules.partners.inventory_models import PartnerInventory
from app.modules.partners.models import PartnerPharmacy
from app.modules.partners.service import PartnerService
from app.modules.prescriptions.models import Prescription
from app.modules.procurement.models import ProcurementRequest
from app.modules.procurement.service import ProcurementService
from app.modules.procurement.state_machine import ProcurementStatus


def _gen_package_code() -> str:
    return f"PKG-{secrets.token_hex(3).upper()}"


def _today_utc() -> date:
    return utc_now().date()


def _haversine_km(
    lat1: float, lon1: float, lat2: float, lon2: float
) -> Decimal:
    r = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return Decimal(str(r * c)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class FulfilmentService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def serialize_fulfilments_for_orders(
        self, order_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, list[FulfilmentOut]]:
        """Bulk serialize all fulfilment packages with location, partner, items, and procurement requests."""
        if not order_ids:
            return {}

        fuls = list(
            (
                await self.db.execute(
                    select(Fulfilment)
                    .options(selectinload(Fulfilment.items))
                    .where(Fulfilment.order_id.in_(order_ids))
                    .order_by(Fulfilment.created_at.asc())
                )
            )
            .scalars()
            .all()
        )
        if not fuls:
            return {oid: [] for oid in order_ids}

        loc_ids = list({f.inventory_location_id for f in fuls})
        partner_ids = list(
            {f.partner_pharmacy_id for f in fuls if f.partner_pharmacy_id is not None}
        )
        med_ids = list({item.medicine_id for f in fuls for item in f.items})
        ful_ids = [f.id for f in fuls]

        locs = {
            row.id: row
            for row in (
                await self.db.execute(
                    select(InventoryLocation).where(InventoryLocation.id.in_(loc_ids))
                )
            )
            .scalars()
            .all()
        }
        meds = (
            {
                row.id: row
                for row in (
                    await self.db.execute(
                        select(Medicine).where(Medicine.id.in_(med_ids))
                    )
                )
                .scalars()
                .all()
            }
            if med_ids
            else {}
        )
        reqs = list(
            (
                await self.db.execute(
                    select(ProcurementRequest)
                    .where(ProcurementRequest.fulfilment_id.in_(ful_ids))
                    .order_by(desc(ProcurementRequest.created_at))
                )
            )
            .scalars()
            .all()
        )
        req_partner_ids = list(
            set(partner_ids) | {r.partner_pharmacy_id for r in reqs}
        )
        partners = (
            {
                row.id: row
                for row in (
                    await self.db.execute(
                        select(PartnerPharmacy).where(
                            PartnerPharmacy.id.in_(req_partner_ids)
                        )
                    )
                )
                .scalars()
                .all()
            }
            if req_partner_ids
            else {}
        )

        reqs_by_ful: dict[uuid.UUID, list[FulfilmentProcurementSummaryOut]] = defaultdict(list)
        for r in reqs:
            p = partners.get(r.partner_pharmacy_id)
            reqs_by_ful[r.fulfilment_id].append(
                FulfilmentProcurementSummaryOut(
                    id=r.id,
                    request_code=r.request_code,
                    partner_pharmacy_id=r.partner_pharmacy_id,
                    partner_pharmacy_name=p.pharmacy_name if p else None,
                    status=r.status,
                    expires_at=r.expires_at,
                    partner_remarks=r.partner_remarks,
                    responded_at=r.responded_at,
                )
            )

        by_order: dict[uuid.UUID, list[FulfilmentOut]] = defaultdict(list)
        for f in fuls:
            loc = locs.get(f.inventory_location_id)
            partner = (
                partners.get(f.partner_pharmacy_id)
                if f.partner_pharmacy_id is not None
                else None
            )
            by_order[f.order_id].append(
                FulfilmentOut(
                    id=f.id,
                    package_code=f.package_code,
                    order_id=f.order_id,
                    source_type=f.source_type,
                    inventory_location_id=f.inventory_location_id,
                    location_name=loc.name if loc else f.source_type,
                    partner_pharmacy_id=f.partner_pharmacy_id,
                    partner_pharmacy_name=partner.pharmacy_name if partner else None,
                    status=f.status,
                    package_subtotal=f.package_subtotal,
                    authorized_delivery_id=f.authorized_delivery_id,
                    failure_reason=f.failure_reason,
                    items=[
                        FulfilmentItemOut(
                            id=it.id,
                            order_item_id=it.order_item_id,
                            medicine_id=it.medicine_id,
                            medicine_name=(
                                meds[it.medicine_id].brand_name
                                if it.medicine_id in meds
                                else "Medicine"
                            ),
                            strength=(
                                meds[it.medicine_id].strength
                                if it.medicine_id in meds
                                else ""
                            ),
                            batch_id=it.batch_id,
                            quantity=it.quantity,
                            unit_price=it.unit_price,
                        )
                        for it in f.items
                    ],
                    procurement_requests=reqs_by_ful.get(f.id, []),
                    created_at=f.created_at,
                    updated_at=f.updated_at,
                )
            )
        return by_order

    async def _load_order_with_context(self, order_id: uuid.UUID) -> Order:
        order = (
            await self.db.execute(
                select(Order)
                .options(
                    selectinload(Order.items),
                    selectinload(Order.fulfilments).selectinload(Fulfilment.items),
                )
                .where(Order.id == order_id)
                .execution_options(populate_existing=True)
            )
        ).scalar_one_or_none()
        if order is None:
            raise NotFoundError("Order not found.")
        return order

    async def _is_prescription_approved(self, order: Order) -> bool:
        if not order.requires_prescription:
            return True
        if order.prescription_id is None:
            return await is_rx_waiver_enabled(self.db)
        rx = (
            await self.db.execute(
                select(Prescription).where(Prescription.id == order.prescription_id)
            )
        ).scalar_one_or_none()
        return rx is not None and rx.status == "APPROVED"

    async def _assert_rx_approved_if_required(self, order: Order) -> None:
        if not await self._is_prescription_approved(order):
            raise ConflictError(
                "Order contains prescription medicines; prescription must be APPROVED by a pharmacist before allocation."
            )

    async def _get_customer_drop_coords(
        self, order: Order
    ) -> tuple[float, float] | None:
        if (
            order.handover_mode == "MEET_AT_LOCATION"
            and order.meet_latitude is not None
            and order.meet_longitude is not None
        ):
            return float(order.meet_latitude), float(order.meet_longitude)
        addr = (
            await self.db.execute(
                select(CustomerAddress).where(
                    CustomerAddress.id == order.delivery_address_id
                )
            )
        ).scalar_one_or_none()
        if addr is not None and addr.latitude is not None and addr.longitude is not None:
            return float(addr.latitude), float(addr.longitude)
        return None

    async def _rank_partners_for_needs(
        self,
        *,
        needed_items: list[tuple[OrderItem, int]],
        drop_coords: tuple[float, float] | None,
        rejected_partner_ids: set[uuid.UUID],
        preferred_partner_id: uuid.UUID | None = None,
    ) -> list[PartnerCandidateOut]:
        """Evaluate APPROVED + OPEN partners covering any subset of needed items."""
        if not needed_items:
            return []

        today = _today_utc()
        partners = list(
            (
                await self.db.execute(
                    select(PartnerPharmacy).where(
                        PartnerPharmacy.verification_status == "APPROVED",
                        PartnerPharmacy.operating_status == "OPEN",
                    )
                )
            )
            .scalars()
            .all()
        )
        if not partners:
            return []

        partner_ids = [p.id for p in partners]
        med_ids = [oi.medicine_id for oi, _ in needed_items]
        inv_rows = (
            await self.db.execute(
                select(PartnerInventory, MedicineBatch)
                .join(MedicineBatch, PartnerInventory.batch_id == MedicineBatch.id)
                .where(
                    PartnerInventory.partner_pharmacy_id.in_(partner_ids),
                    PartnerInventory.medicine_id.in_(med_ids),
                    PartnerInventory.is_available.is_(True),
                    MedicineBatch.is_recalled.is_(False),
                    MedicineBatch.expiry_date > today,
                    (PartnerInventory.total_quantity - PartnerInventory.reserved_quantity)
                    > 0,
                )
                .order_by(MedicineBatch.expiry_date.asc(), PartnerInventory.id.asc())
            )
        ).all()

        # Group (partner_id, medicine_id) -> list[(PartnerInventory, MedicineBatch)]
        stock_map: dict[tuple[uuid.UUID, uuid.UUID], list[tuple[PartnerInventory, MedicineBatch]]] = defaultdict(list)
        for pinv, batch in inv_rows:
            stock_map[(pinv.partner_pharmacy_id, pinv.medicine_id)].append((pinv, batch))

        candidates: list[PartnerCandidateOut] = []
        total_needed = len(needed_items)

        for p in partners:
            quotes: list[PartnerCandidateItemQuoteOut] = []
            est_subtotal = Decimal("0.00")

            for oi, need_qty in needed_items:
                batches = stock_map.get((p.id, oi.medicine_id), [])
                avail_qty = sum(
                    pinv.total_quantity - pinv.reserved_quantity
                    for pinv, _batch in batches
                )
                if avail_qty >= need_qty and batches:
                    first_pinv, first_batch = batches[0]
                    unit_price = first_pinv.partner_price
                    est_subtotal += unit_price * need_qty
                    quotes.append(
                        PartnerCandidateItemQuoteOut(
                            order_item_id=oi.id,
                            medicine_id=oi.medicine_id,
                            medicine_name=oi.medicine_name_snapshot,
                            needed_qty=need_qty,
                            available_qty=avail_qty,
                            unit_price=unit_price,
                            nearest_expiry=first_batch.expiry_date,
                        )
                    )

            if not quotes:
                continue

            dist_km: Decimal | None = None
            if drop_coords is not None:
                dist_km = _haversine_km(
                    drop_coords[0],
                    drop_coords[1],
                    float(p.latitude),
                    float(p.longitude),
                )

            covered_count = len(quotes)
            covers_all = covered_count == total_needed
            was_rejected = p.id in rejected_partner_ids

            score_val = 0.0
            if not was_rejected:
                score_val += 10000.0
            if preferred_partner_id is not None and p.id == preferred_partner_id:
                score_val += 5000.0
            score_val += covered_count * 1000.0
            if covers_all:
                score_val += 500.0
            if dist_km is not None:
                score_val -= float(dist_km) * 10.0
            score_val -= float(est_subtotal) * 0.2

            candidates.append(
                PartnerCandidateOut(
                    partner_pharmacy_id=p.id,
                    pharmacy_name=p.pharmacy_name,
                    city=p.city,
                    verification_status=p.verification_status,
                    operating_status=p.operating_status,
                    distance_km=dist_km,
                    covers_all_needed_items=covers_all,
                    covered_item_count=covered_count,
                    total_needed_items=total_needed,
                    estimated_subtotal=est_subtotal.quantize(Decimal("0.01")),
                    already_rejected_for_order=was_rejected,
                    score=Decimal(str(round(score_val, 2))),
                    item_quotes=quotes,
                )
            )

        candidates.sort(key=lambda c: c.score, reverse=True)
        return candidates

    async def build_allocation_plan(
        self,
        order_id: uuid.UUID,
        *,
        preferred_partner_id: uuid.UUID | None = None,
    ) -> AllocationPlanOut:
        exp_res = await InventoryService(self.db).expire_stale_reservations_in_tx()
        exp_req = await ProcurementService(self.db).expire_overdue_requests_in_tx()
        if exp_res > 0 or exp_req > 0:
            await self.db.commit()

        order = await self._load_order_with_context(order_id)
        rx_ok = await self._is_prescription_approved(order)
        today = _today_utc()

        # Check aggregate eligible Hub stock per medicine
        med_ids = [oi.medicine_id for oi in order.items]
        hub_rows = (
            await self.db.execute(
                select(HubInventory)
                .join(MedicineBatch, HubInventory.batch_id == MedicineBatch.id)
                .join(InventoryLocation, HubInventory.location_id == InventoryLocation.id)
                .where(
                    HubInventory.medicine_id.in_(med_ids),
                    InventoryLocation.location_type == "HUB",
                    InventoryLocation.is_active.is_(True),
                    MedicineBatch.is_recalled.is_(False),
                    MedicineBatch.expiry_date > today,
                    (HubInventory.total_quantity - HubInventory.reserved_quantity) > 0,
                )
            )
        ).scalars().all()

        hub_avail_map: dict[uuid.UUID, int] = defaultdict(int)
        for inv in hub_rows:
            hub_avail_map[inv.medicine_id] += inv.total_quantity - inv.reserved_quantity

        # Also track running Hub allocation across duplicate items if ever present
        remaining_hub = dict(hub_avail_map)
        line_hub_split: list[tuple[OrderItem, int, int, int]] = []
        partner_needed_items: list[tuple[OrderItem, int]] = []

        for oi in order.items:
            avail_now = remaining_hub.get(oi.medicine_id, 0)
            hub_take = min(avail_now, oi.quantity)
            remaining_hub[oi.medicine_id] = max(0, avail_now - hub_take)
            partner_need = oi.quantity - hub_take
            line_hub_split.append((oi, avail_now, hub_take, partner_need))
            if partner_need > 0:
                partner_needed_items.append((oi, partner_need))

        rejected_reqs = (
            await self.db.execute(
                select(ProcurementRequest.partner_pharmacy_id).where(
                    ProcurementRequest.order_id == order.id,
                    ProcurementRequest.status == ProcurementStatus.REJECTED.value,
                )
            )
        ).scalars().all()
        rejected_partner_ids = set(rejected_reqs)

        drop_coords = await self._get_customer_drop_coords(order)
        candidates = await self._rank_partners_for_needs(
            needed_items=partner_needed_items,
            drop_coords=drop_coords,
            rejected_partner_ids=rejected_partner_ids,
            preferred_partner_id=preferred_partner_id,
        )

        # Recommend top candidate covering each needed item
        lines_out: list[AllocationLinePlanOut] = []
        uncovered_msgs: list[str] = []

        for oi, hub_avail, hub_take, partner_need in line_hub_split:
            if partner_need == 0:
                lines_out.append(
                    AllocationLinePlanOut(
                        order_item_id=oi.id,
                        medicine_id=oi.medicine_id,
                        medicine_name=oi.medicine_name_snapshot,
                        strength=oi.strength_snapshot,
                        requested_qty=oi.quantity,
                        hub_available_qty=hub_avail,
                        hub_allocated_qty=hub_take,
                        partner_needed_qty=0,
                        recommended_partner_id=None,
                        recommended_partner_name=None,
                        uncovered_qty=0,
                        eligible_partners=[],
                    )
                )
                continue

            item_candidates = [
                c
                for c in candidates
                if any(q.order_item_id == oi.id for q in c.item_quotes)
            ]
            # Prefer a non-rejected candidate first
            usable = [c for c in item_candidates if not c.already_rejected_for_order]
            chosen = usable[0] if usable else None
            uncovered = 0 if chosen is not None else partner_need
            if uncovered > 0:
                uncovered_msgs.append(
                    f"{oi.medicine_name_snapshot} ({oi.strength_snapshot}): need {partner_need}, no eligible partner stock"
                )

            lines_out.append(
                AllocationLinePlanOut(
                    order_item_id=oi.id,
                    medicine_id=oi.medicine_id,
                    medicine_name=oi.medicine_name_snapshot,
                    strength=oi.strength_snapshot,
                    requested_qty=oi.quantity,
                    hub_available_qty=hub_avail,
                    hub_allocated_qty=hub_take,
                    partner_needed_qty=partner_need,
                    recommended_partner_id=(
                        chosen.partner_pharmacy_id if chosen else None
                    ),
                    recommended_partner_name=(chosen.pharmacy_name if chosen else None),
                    uncovered_qty=uncovered,
                    eligible_partners=item_candidates,
                )
            )

        can_auto = rx_ok and len(uncovered_msgs) == 0
        reason: str | None = order.intervention_reason
        if uncovered_msgs:
            reason = "Insufficient stock for: " + "; ".join(uncovered_msgs)
        elif not rx_ok:
            reason = "Prescription must be APPROVED by pharmacist before allocation."

        return AllocationPlanOut(
            order_id=order.id,
            order_number=order.order_number,
            order_status=order.status,
            requires_prescription=order.requires_prescription,
            prescription_approved=rx_ok,
            can_auto_allocate=can_auto,
            needs_intervention=(order.needs_intervention or len(uncovered_msgs) > 0),
            intervention_reason=reason,
            lines=lines_out,
            candidate_partners=candidates,
        )

    async def allocate_order(
        self,
        admin: CurrentPrincipal,
        order_id: uuid.UUID,
        payload: OrderAllocateRequest,
    ) -> OrderAllocationResultOut:
        """Execute atomic Hub-first + Partner-sourcing allocation for an approved order."""
        order = await self._load_order_with_context(order_id)
        if order.status != OrderStatus.APPROVED.value:
            raise ConflictError(
                f"Order must be in APPROVED status before allocation (current: {order.status})."
            )

        await self._assert_rx_approved_if_required(order)

        active_fuls = [
            f
            for f in order.fulfilments
            if f.status != FulfilmentStatus.CANCELLED.value
        ]
        if active_fuls:
            raise ConflictError("Order already has active fulfilment packages.")

        plan = await self.build_allocation_plan(
            order_id, preferred_partner_id=payload.preferred_partner_id
        )

        # Apply any explicit admin overrides per order_item_id
        oi_map = {oi.id: oi for oi in order.items}
        assigned_partner_by_item: dict[uuid.UUID, uuid.UUID] = {}
        missing_items: list[str] = []

        for line in plan.lines:
            if line.partner_needed_qty == 0:
                continue
            override_pid = payload.partner_overrides.get(str(line.order_item_id))
            if override_pid is not None:
                match = next(
                    (
                        c
                        for c in line.eligible_partners
                        if c.partner_pharmacy_id == override_pid
                    ),
                    None,
                )
                if match is None:
                    raise ConflictError(
                        f"Selected partner {override_pid} is not eligible or lacks stock for {line.medicine_name}."
                    )
                assigned_partner_by_item[line.order_item_id] = override_pid
            elif line.recommended_partner_id is not None:
                assigned_partner_by_item[line.order_item_id] = line.recommended_partner_id
            else:
                missing_items.append(
                    f"{line.medicine_name} (short {line.partner_needed_qty})"
                )

        if missing_items:
            reason = (
                "No suitable Hub or eligible verified Partner stock available for: "
                + ", ".join(missing_items)
            )
            order.needs_intervention = True
            order.intervention_reason = reason
            await record_audit_log(
                self.db,
                actor_user_id=admin.user_id,
                actor_role=admin.active_role.value,
                action="ORDER_NEEDS_INTERVENTION",
                resource_type="order",
                resource_id=str(order.id),
                after_state={"needs_intervention": True, "reason": reason},
            )
            await self.db.commit()
            refreshed_plan = await self.build_allocation_plan(
                order_id, preferred_partner_id=payload.preferred_partner_id
            )
            return OrderAllocationResultOut(
                order_id=order.id,
                order_number=order.order_number,
                order_status=order.status,
                allocated=False,
                needs_intervention=True,
                intervention_reason=reason,
                packages=[],
                procurement_requests_created=[],
                plan=refreshed_plan,
            )

        inv_service = InventoryService(self.db)
        inv_repo = InventoryRepository(self.db)
        partner_service = PartnerService(self.db)
        proc_service = ProcurementService(self.db)

        created_req_codes: list[str] = []

        # 1. Hub Package (atomic FEFO reservation)
        hub_lines = [line for line in plan.lines if line.hub_allocated_qty > 0]
        if hub_lines:
            hub_loc = await inv_repo.get_or_create_default_hub()
            hub_ful = Fulfilment(
                package_code=_gen_package_code(),
                order_id=order.id,
                source_type="HUB",
                inventory_location_id=hub_loc.id,
                partner_pharmacy_id=None,
                status=FulfilmentStatus.STOCK_RESERVED.value,
            )
            self.db.add(hub_ful)
            await self.db.flush()

            hub_subtotal = Decimal("0.00")
            for line in hub_lines:
                oi = oi_map[line.order_item_id]
                reservations = await inv_service.reserve_hub_stock_in_tx(
                    medicine_id=oi.medicine_id,
                    quantity=line.hub_allocated_qty,
                    order_id=order.id,
                    order_item_id=oi.id,
                    actor_user_id=admin.user_id,
                    fulfilment_id=hub_ful.id,
                    ttl_minutes=60,
                )
                hub_subtotal += oi.unit_price * line.hub_allocated_qty
                self.db.add(
                    FulfilmentItem(
                        fulfilment_id=hub_ful.id,
                        order_item_id=oi.id,
                        medicine_id=oi.medicine_id,
                        batch_id=(
                            reservations[0].batch_id if len(reservations) == 1 else None
                        ),
                        quantity=line.hub_allocated_qty,
                        unit_price=oi.unit_price,
                    )
                )
            hub_ful.package_subtotal = hub_subtotal.quantize(Decimal("0.01"))
            await self.db.flush()

        # 2. Partner Packages (grouped per partner -> zero partner stock reserved until partner accepts!)
        partner_groups: dict[uuid.UUID, list[AllocationLinePlanOut]] = defaultdict(list)
        for line in plan.lines:
            if line.partner_needed_qty > 0:
                pid = assigned_partner_by_item[line.order_item_id]
                partner_groups[pid].append(line)

        if partner_groups:
            partner_rows = {
                p.id: p
                for p in (
                    await self.db.execute(
                        select(PartnerPharmacy).where(
                            PartnerPharmacy.id.in_(list(partner_groups.keys()))
                        )
                    )
                )
                .scalars()
                .all()
            }

            for pid, p_lines in partner_groups.items():
                partner = partner_rows[pid]
                p_loc = await partner_service.ensure_partner_location(partner)
                p_ful = Fulfilment(
                    package_code=_gen_package_code(),
                    order_id=order.id,
                    source_type="PARTNER",
                    inventory_location_id=p_loc.id,
                    partner_pharmacy_id=partner.id,
                    status=FulfilmentStatus.AWAITING_PARTNER_CONFIRMATION.value,
                )
                self.db.add(p_ful)
                await self.db.flush()

                p_subtotal = Decimal("0.00")
                req_pairs: list[tuple[OrderItem, int]] = []
                # Pick candidate quote price when available
                cand = next(
                    (c for c in plan.candidate_partners if c.partner_pharmacy_id == pid),
                    None,
                )
                quote_map = (
                    {q.order_item_id: q.unit_price for q in cand.item_quotes}
                    if cand
                    else {}
                )
                for line in p_lines:
                    oi = oi_map[line.order_item_id]
                    quoted_price = quote_map.get(oi.id, oi.unit_price)
                    p_subtotal += quoted_price * line.partner_needed_qty
                    req_pairs.append((oi, line.partner_needed_qty))
                    self.db.add(
                        FulfilmentItem(
                            fulfilment_id=p_ful.id,
                            order_item_id=oi.id,
                            medicine_id=oi.medicine_id,
                            batch_id=None,
                            quantity=line.partner_needed_qty,
                            unit_price=quoted_price,
                        )
                    )
                p_ful.package_subtotal = p_subtotal.quantize(Decimal("0.01"))
                await self.db.flush()

                proc_req = await proc_service.create_sourcing_request_in_tx(
                    admin_user_id=admin.user_id,
                    order=order,
                    partner=partner,
                    fulfilment=p_ful,
                    items=req_pairs,
                    expires_in_minutes=payload.expires_in_minutes,
                )
                created_req_codes.append(proc_req.request_code)

        assert_order_transition(order.status, OrderStatus.PROCESSING)
        order.status = OrderStatus.PROCESSING.value
        order.needs_intervention = False
        order.intervention_reason = None

        await record_audit_log(
            self.db,
            actor_user_id=admin.user_id,
            actor_role=admin.active_role.value,
            action="ORDER_ALLOCATED",
            resource_type="order",
            resource_id=str(order.id),
            after_state={
                "status": order.status,
                "hub_items": len(hub_lines),
                "partner_packages": len(partner_groups),
                "procurement_requests": created_req_codes,
            },
        )
        await self.db.commit()

        if partner_groups:
            from app.modules.deliveries.ws import ws_hub

            for pid in partner_groups:
                await ws_hub.broadcast(
                    f"partner:{pid}",
                    "PARTNER_REQUEST_CREATED",
                    {"order_id": str(order.id)},
                )

        packages_map = await self.serialize_fulfilments_for_orders([order.id])
        refreshed_plan = await self.build_allocation_plan(order.id)
        return OrderAllocationResultOut(
            order_id=order.id,
            order_number=order.order_number,
            order_status=order.status,
            allocated=True,
            needs_intervention=False,
            intervention_reason=None,
            packages=packages_map.get(order.id, []),
            procurement_requests_created=created_req_codes,
            plan=refreshed_plan,
        )

    async def list_package_candidates(
        self, fulfilment_id: uuid.UUID
    ) -> list[PartnerCandidateOut]:
        ful = (
            await self.db.execute(
                select(Fulfilment)
                .options(selectinload(Fulfilment.items))
                .where(Fulfilment.id == fulfilment_id)
            )
        ).scalar_one_or_none()
        if ful is None:
            raise NotFoundError("Fulfilment package not found.")

        order = await self._load_order_with_context(ful.order_id)
        oi_map = {oi.id: oi for oi in order.items}
        needed_items = [(oi_map[it.order_item_id], it.quantity) for it in ful.items]

        rejected_reqs = (
            await self.db.execute(
                select(ProcurementRequest.partner_pharmacy_id).where(
                    ProcurementRequest.order_id == order.id,
                    ProcurementRequest.status == ProcurementStatus.REJECTED.value,
                )
            )
        ).scalars().all()

        drop_coords = await self._get_customer_drop_coords(order)
        candidates = await self._rank_partners_for_needs(
            needed_items=needed_items,
            drop_coords=drop_coords,
            rejected_partner_ids=set(rejected_reqs),
        )
        return [c for c in candidates if c.covers_all_needed_items]

    async def reassign_partner(
        self,
        admin: CurrentPrincipal,
        fulfilment_id: uuid.UUID,
        payload: ReassignPartnerRequest,
    ) -> FulfilmentOut:
        """Select another eligible partner after rejection/expiry without reserving stock yet."""
        ful = (
            await self.db.execute(
                select(Fulfilment)
                .options(selectinload(Fulfilment.items))
                .where(Fulfilment.id == fulfilment_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if ful is None:
            raise NotFoundError("Fulfilment package not found.")
        if ful.source_type != "PARTNER":
            raise ConflictError("Only PARTNER packages can be reassigned to a partner.")
        if ful.status != FulfilmentStatus.STOCK_CHECK.value:
            raise ConflictError(
                f"Package must be in STOCK_CHECK status before reassigning partner (current: {ful.status})."
            )

        active_req = (
            await self.db.execute(
                select(ProcurementRequest).where(
                    ProcurementRequest.fulfilment_id == ful.id,
                    ProcurementRequest.status.notin_(
                        [
                            ProcurementStatus.REJECTED.value,
                            ProcurementStatus.CANCELLED.value,
                            ProcurementStatus.EXPIRED.value,
                        ]
                    ),
                )
            )
        ).scalar_one_or_none()
        if active_req is not None:
            raise ConflictError(
                f"Package already has an active sourcing request ({active_req.request_code})."
            )

        partner = (
            await self.db.execute(
                select(PartnerPharmacy).where(
                    PartnerPharmacy.id == payload.partner_pharmacy_id
                )
            )
        ).scalar_one_or_none()
        if partner is None:
            raise NotFoundError("Selected partner pharmacy not found.")
        if partner.verification_status != "APPROVED":
            raise ConflictError("Selected partner pharmacy is not APPROVED.")
        if partner.operating_status != "OPEN":
            raise ConflictError(
                f"Selected partner pharmacy is currently {partner.operating_status}; must be OPEN."
            )

        order = await self._load_order_with_context(ful.order_id)
        await self._assert_rx_approved_if_required(order)

        # Verify eligible stock at new partner for all package items
        today = _today_utc()
        oi_map = {oi.id: oi for oi in order.items}
        req_pairs: list[tuple[OrderItem, int]] = []
        new_subtotal = Decimal("0.00")

        for item in ful.items:
            inv_rows = (
                await self.db.execute(
                    select(PartnerInventory, MedicineBatch)
                    .join(MedicineBatch, PartnerInventory.batch_id == MedicineBatch.id)
                    .where(
                        PartnerInventory.partner_pharmacy_id == partner.id,
                        PartnerInventory.medicine_id == item.medicine_id,
                        PartnerInventory.is_available.is_(True),
                        MedicineBatch.is_recalled.is_(False),
                        MedicineBatch.expiry_date > today,
                        (
                            PartnerInventory.total_quantity
                            - PartnerInventory.reserved_quantity
                        )
                        > 0,
                    )
                    .order_by(MedicineBatch.expiry_date.asc(), PartnerInventory.id.asc())
                )
            ).all()
            avail = sum(
                pinv.total_quantity - pinv.reserved_quantity for pinv, _ in inv_rows
            )
            oi = oi_map[item.order_item_id]
            if avail < item.quantity:
                raise ConflictError(
                    f"{partner.pharmacy_name} lacks eligible stock for {oi.medicine_name_snapshot} ({avail} < {item.quantity})."
                )
            unit_price = inv_rows[0][0].partner_price
            item.unit_price = unit_price
            new_subtotal += unit_price * item.quantity
            req_pairs.append((oi, item.quantity))

        partner_service = PartnerService(self.db)
        new_loc = await partner_service.ensure_partner_location(partner)

        before = {
            "partner_pharmacy_id": str(ful.partner_pharmacy_id),
            "status": ful.status,
        }
        assert_fulfilment_transition(
            ful.status, FulfilmentStatus.AWAITING_PARTNER_CONFIRMATION
        )
        ful.partner_pharmacy_id = partner.id
        ful.inventory_location_id = new_loc.id
        ful.status = FulfilmentStatus.AWAITING_PARTNER_CONFIRMATION.value
        ful.failure_reason = None
        ful.package_subtotal = new_subtotal.quantize(Decimal("0.01"))

        proc_req = await ProcurementService(self.db).create_sourcing_request_in_tx(
            admin_user_id=admin.user_id,
            order=order,
            partner=partner,
            fulfilment=ful,
            items=req_pairs,
            expires_in_minutes=payload.expires_in_minutes,
        )

        # Clear intervention flag if no remaining packages need attention
        stuck_others = [
            other
            for other in order.fulfilments
            if other.id != ful.id
            and other.status
            in {FulfilmentStatus.STOCK_CHECK.value, FulfilmentStatus.FAILED.value}
        ]
        if not stuck_others:
            order.needs_intervention = False
            order.intervention_reason = None

        await record_audit_log(
            self.db,
            actor_user_id=admin.user_id,
            actor_role=admin.active_role.value,
            action="FULFILMENT_PARTNER_REASSIGNED",
            resource_type="fulfilment",
            resource_id=str(ful.id),
            before_state=before,
            after_state={
                "partner_pharmacy_id": str(partner.id),
                "request_code": proc_req.request_code,
                "status": ful.status,
            },
        )
        await self.db.commit()
        serialized = await self.serialize_fulfilments_for_orders([order.id])
        return next(f for f in serialized[order.id] if f.id == ful.id)

    async def advance_hub_package(
        self,
        admin: CurrentPrincipal,
        fulfilment_id: uuid.UUID,
        payload: HubAdvanceRequest,
    ) -> FulfilmentOut:
        ful = (
            await self.db.execute(
                select(Fulfilment).where(Fulfilment.id == fulfilment_id).with_for_update()
            )
        ).scalar_one_or_none()
        if ful is None:
            raise NotFoundError("Fulfilment package not found.")
        if ful.source_type != "HUB":
            raise ConflictError("Only HUB packages can be advanced from the Central Hub workbench.")

        target = FulfilmentStatus(payload.target_status)
        assert_fulfilment_transition(ful.status, target)
        before = {"status": ful.status}
        ful.status = target.value

        await record_audit_log(
            self.db,
            actor_user_id=admin.user_id,
            actor_role=admin.active_role.value,
            action=f"HUB_PACKAGE_{target.value}",
            resource_type="fulfilment",
            resource_id=str(ful.id),
            before_state=before,
            after_state={"status": ful.status, "notes": payload.notes},
        )
        await self.db.commit()
        serialized = await self.serialize_fulfilments_for_orders([ful.order_id])
        return next(f for f in serialized[ful.order_id] if f.id == ful.id)

    async def get_order_fulfilments(
        self, principal: CurrentPrincipal, order_id: uuid.UUID
    ) -> list[FulfilmentOut]:
        order = await self._load_order_with_context(order_id)
        if RoleCode.ADMIN_PHARMACIST not in principal.roles:
            profile = (
                await self.db.execute(
                    select(CustomerProfile).where(
                        CustomerProfile.user_id == principal.user_id
                    )
                )
            ).scalar_one_or_none()
            if profile is None or order.customer_id != profile.id:
                raise AuthorizationError(
                    "You are not authorized to view packages for this order."
                )
        serialized = await self.serialize_fulfilments_for_orders([order.id])
        return serialized.get(order.id, [])

    async def sync_order_status_from_fulfilments_in_tx(
        self,
        order_id: uuid.UUID,
        *,
        actor_user_id: uuid.UUID | None = None,
    ) -> str:
        """Roll up multi-package statuses into parent Order without premature completion."""
        await self.db.flush()
        order = await self._load_order_with_context(order_id)
        active = [
            f
            for f in order.fulfilments
            if f.status != FulfilmentStatus.CANCELLED.value
        ]
        if not active:
            return order.status

        statuses = [f.status for f in active]
        delivered_count = sum(1 for s in statuses if s == FulfilmentStatus.DELIVERED.value)
        dispatched_any = any(
            s in {FulfilmentStatus.PICKED_UP.value, FulfilmentStatus.OUT_FOR_DELIVERY.value}
            for s in statuses
        )

        if delivered_count == len(active):
            target = OrderStatus.COMPLETED
        elif delivered_count > 0:
            target = OrderStatus.PARTIALLY_FULFILLED
        elif dispatched_any:
            target = OrderStatus.OUT_FOR_DELIVERY
        else:
            target = OrderStatus.PROCESSING

        stuck = any(
            s in {
                FulfilmentStatus.STOCK_CHECK.value,
                FulfilmentStatus.FAILED.value,
                FulfilmentStatus.RETURNED.value,
            }
            for s in statuses
        )
        if not stuck and order.needs_intervention:
            order.needs_intervention = False
            order.intervention_reason = None

        current_enum = OrderStatus(order.status)
        if current_enum != target:
            allowed = ALLOWED_ORDER_TRANSITIONS.get(current_enum, frozenset())
            if target in allowed:
                before = {"status": order.status}
                order.status = target.value
                await record_audit_log(
                    self.db,
                    actor_user_id=actor_user_id,
                    actor_role="SYSTEM",
                    action="ORDER_STATUS_SYNCED",
                    resource_type="order",
                    resource_id=str(order.id),
                    before_state=before,
                    after_state={
                        "status": order.status,
                        "package_statuses": statuses,
                    },
                )
        await self.db.flush()
        return order.status
