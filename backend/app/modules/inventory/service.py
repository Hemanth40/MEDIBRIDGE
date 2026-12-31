"""Service layer for Hub inventory, batch control, FEFO reservations, and alerts."""

from datetime import date, timedelta
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_log
from app.core.database import utc_now
from app.core.exceptions import ConflictError, MediBridgeError, NotFoundError
from app.core.permissions import CurrentPrincipal
from app.modules.inventory.models import (
    HubInventory,
    InventoryLocation,
    InventoryMovement,
    InventoryReservation,
    MedicineBatch,
)
from app.modules.inventory.repository import InventoryRepository
from app.modules.inventory.schemas import (
    BatchRecallRequest,
    ExpiringBatchAlert,
    HubAdjustRequest,
    HubInventoryItemOut,
    HubStockInRequest,
    InventoryAlertsResponse,
    InventoryMovementOut,
    LowStockMedicineAlert,
)
from app.modules.medicines.models import Medicine


class InsufficientStockError(ConflictError):
    error_code = "INSUFFICIENT_STOCK"


def _today_utc() -> date:
    return utc_now().date()


def _to_item_out(
    inv: HubInventory,
    med: Medicine,
    batch: MedicineBatch,
    loc: InventoryLocation,
    *,
    today: date,
) -> HubInventoryItemOut:
    avail = inv.total_quantity - inv.reserved_quantity
    return HubInventoryItemOut(
        id=inv.id,
        location_id=loc.id,
        location_code=loc.code,
        medicine_id=med.id,
        sku=med.sku,
        brand_name=med.brand_name,
        generic_name=med.generic_name,
        strength=med.strength,
        batch_id=batch.id,
        batch_number=batch.batch_number,
        manufactured_date=batch.manufactured_date,
        expiry_date=batch.expiry_date,
        is_recalled=batch.is_recalled,
        is_expired=batch.expiry_date <= today,
        total_quantity=inv.total_quantity,
        reserved_quantity=inv.reserved_quantity,
        available_quantity=avail,
        reorder_threshold=inv.reorder_threshold,
        unit_cost=inv.unit_cost,
        updated_at=inv.updated_at,
    )


class InventoryService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = InventoryRepository(db)

    async def stock_in(
        self, admin: CurrentPrincipal, payload: HubStockInRequest
    ) -> HubInventoryItemOut:
        today = _today_utc()
        if payload.expiry_date <= today:
            raise MediBridgeError(
                "Cannot stock in an already expired batch.",
                status_code=422,
                error_code="EXPIRED_BATCH_REJECTED",
            )

        med = await self.repo.get_medicine(payload.medicine_id)
        if med is None:
            raise NotFoundError("Medicine not found.")

        hub = await self.repo.get_or_create_default_hub()
        batch = await self.repo.get_or_create_batch(
            medicine_id=med.id,
            batch_number=payload.batch_number,
            manufactured_date=payload.manufactured_date,
            expiry_date=payload.expiry_date,
            owner_location_id=hub.id,
        )
        if batch.expiry_date != payload.expiry_date:
            raise ConflictError(
                f"Batch {batch.batch_number} already exists with expiry {batch.expiry_date}."
            )
        if batch.is_recalled:
            raise ConflictError(f"Batch {batch.batch_number} is recalled.")

        inv = await self.repo.get_hub_inventory_row(
            location_id=hub.id,
            medicine_id=med.id,
            batch_id=batch.id,
            for_update=True,
        )
        if inv is None:
            inv = HubInventory(
                location_id=hub.id,
                medicine_id=med.id,
                batch_id=batch.id,
                total_quantity=payload.quantity,
                reserved_quantity=0,
                reorder_threshold=payload.reorder_threshold,
                unit_cost=payload.unit_cost,
            )
            self.db.add(inv)
        else:
            inv.total_quantity += payload.quantity
            inv.reorder_threshold = payload.reorder_threshold
            inv.unit_cost = payload.unit_cost
        await self.db.flush()

        self.db.add(
            InventoryMovement(
                source_type="HUB",
                inventory_location_id=hub.id,
                medicine_id=med.id,
                batch_id=batch.id,
                movement_type="STOCK_IN",
                quantity_delta=payload.quantity,
                reserved_delta=0,
                balance_total_after=inv.total_quantity,
                balance_reserved_after=inv.reserved_quantity,
                reference_type="STOCK_IN",
                actor_user_id=admin.user_id,
                notes=payload.notes or f"Stocked batch {batch.batch_number}",
            )
        )
        await record_audit_log(
            self.db,
            actor_user_id=admin.user_id,
            actor_role=admin.active_role.value,
            action="HUB_STOCK_IN",
            resource_type="hub_inventory",
            resource_id=str(inv.id),
            after_state={
                "medicine_id": str(med.id),
                "batch_number": batch.batch_number,
                "quantity_added": payload.quantity,
                "total_quantity": inv.total_quantity,
            },
        )
        await self.db.commit()
        await self.db.refresh(inv)
        return _to_item_out(inv, med, batch, hub, today=today)

    async def adjust_stock(
        self, admin: CurrentPrincipal, payload: HubAdjustRequest
    ) -> HubInventoryItemOut:
        inv = await self.repo.get_hub_inventory_by_id(
            payload.hub_inventory_id, for_update=True
        )
        if inv is None:
            raise NotFoundError("Hub inventory record not found.")

        if payload.movement_type == "EXPIRE_WRITEOFF":
            unreserved = inv.total_quantity - inv.reserved_quantity
            delta = -unreserved if payload.quantity_delta == 0 else payload.quantity_delta
            if delta > 0:
                raise MediBridgeError("EXPIRE_WRITEOFF quantity_delta must be <= 0.")
        else:
            delta = payload.quantity_delta

        new_total = inv.total_quantity + delta
        if new_total < 0:
            raise ConflictError("Total stock cannot become negative.")
        if new_total < inv.reserved_quantity:
            raise ConflictError(
                f"Cannot reduce total_quantity below active reserved_quantity ({inv.reserved_quantity})."
            )

        before = {"total_quantity": inv.total_quantity, "reserved_quantity": inv.reserved_quantity}
        inv.total_quantity = new_total
        await self.db.flush()

        self.db.add(
            InventoryMovement(
                source_type="HUB",
                inventory_location_id=inv.location_id,
                medicine_id=inv.medicine_id,
                batch_id=inv.batch_id,
                movement_type=payload.movement_type,
                quantity_delta=delta,
                reserved_delta=0,
                balance_total_after=inv.total_quantity,
                balance_reserved_after=inv.reserved_quantity,
                reference_type="ADJUSTMENT",
                actor_user_id=admin.user_id,
                notes=payload.notes.strip(),
            )
        )
        await record_audit_log(
            self.db,
            actor_user_id=admin.user_id,
            actor_role=admin.active_role.value,
            action=f"HUB_{payload.movement_type}",
            resource_type="hub_inventory",
            resource_id=str(inv.id),
            before_state=before,
            after_state={"total_quantity": inv.total_quantity, "notes": payload.notes.strip()},
        )
        await self.db.commit()
        await self.db.refresh(inv)
        med = await self.repo.get_medicine(inv.medicine_id)
        return _to_item_out(inv, med, inv.batch, inv.location, today=_today_utc())

    async def set_batch_recall(
        self,
        admin: CurrentPrincipal,
        batch_id: uuid.UUID,
        payload: BatchRecallRequest,
    ) -> dict[str, object]:
        batch = (
            await self.db.execute(
                select(MedicineBatch).where(MedicineBatch.id == batch_id)
            )
        ).scalar_one_or_none()
        if batch is None:
            raise NotFoundError("Medicine batch not found.")

        before = {"is_recalled": batch.is_recalled}
        batch.is_recalled = payload.is_recalled
        await record_audit_log(
            self.db,
            actor_user_id=admin.user_id,
            actor_role=admin.active_role.value,
            action="BATCH_RECALL_UPDATED",
            resource_type="medicine_batch",
            resource_id=str(batch.id),
            before_state=before,
            after_state={"is_recalled": batch.is_recalled, "reason": payload.reason},
        )
        await self.db.commit()
        return {"batch_id": str(batch.id), "is_recalled": batch.is_recalled}

    async def list_hub_inventory(
        self, *, medicine_id: uuid.UUID | None = None
    ) -> list[HubInventoryItemOut]:
        today = _today_utc()
        rows = await self.repo.list_hub_inventory_rows(medicine_id=medicine_id)
        return [
            _to_item_out(inv, med, batch, loc, today=today)
            for inv, med, batch, loc in rows
        ]

    async def list_movements(
        self, *, medicine_id: uuid.UUID | None = None, limit: int = 100
    ) -> list[InventoryMovementOut]:
        rows = await self.repo.list_movements(medicine_id=medicine_id, limit=limit)
        return [InventoryMovementOut.model_validate(m) for m in rows]

    async def get_alerts(self, *, expiring_days: int = 30) -> InventoryAlertsResponse:
        today = _today_utc()
        horizon = today + timedelta(days=expiring_days)
        rows = await self.repo.list_hub_inventory_rows()
        active_meds = (
            await self.db.execute(select(Medicine).where(Medicine.is_active.is_(True)))
        ).scalars().all()

        med_avail: dict[uuid.UUID, int] = {m.id: 0 for m in active_meds}
        med_thresh: dict[uuid.UUID, int] = {m.id: 20 for m in active_meds}
        expiring_soon: list[ExpiringBatchAlert] = []
        expired_with_stock: list[ExpiringBatchAlert] = []

        for inv, med, batch, _loc in rows:
            avail = inv.total_quantity - inv.reserved_quantity
            if med.id in med_thresh:
                med_thresh[med.id] = max(med_thresh[med.id], inv.reorder_threshold)
            if not batch.is_recalled and batch.expiry_date > today:
                med_avail[med.id] = med_avail.get(med.id, 0) + avail

            days_rem = (batch.expiry_date - today).days
            if batch.expiry_date <= today and inv.total_quantity > 0:
                expired_with_stock.append(
                    ExpiringBatchAlert(
                        hub_inventory_id=inv.id,
                        medicine_id=med.id,
                        brand_name=med.brand_name,
                        batch_number=batch.batch_number,
                        expiry_date=batch.expiry_date,
                        days_remaining=days_rem,
                        total_quantity=inv.total_quantity,
                        available_quantity=avail,
                    )
                )
            elif today < batch.expiry_date <= horizon and avail > 0:
                expiring_soon.append(
                    ExpiringBatchAlert(
                        hub_inventory_id=inv.id,
                        medicine_id=med.id,
                        brand_name=med.brand_name,
                        batch_number=batch.batch_number,
                        expiry_date=batch.expiry_date,
                        days_remaining=days_rem,
                        total_quantity=inv.total_quantity,
                        available_quantity=avail,
                    )
                )

        low_stock = [
            LowStockMedicineAlert(
                medicine_id=m.id,
                sku=m.sku,
                brand_name=m.brand_name,
                strength=m.strength,
                available_quantity=med_avail[m.id],
                reorder_threshold=med_thresh[m.id],
            )
            for m in active_meds
            if med_avail[m.id] <= med_thresh[m.id]
        ]
        low_stock.sort(key=lambda x: x.available_quantity)
        expiring_soon.sort(key=lambda x: x.expiry_date)
        expired_with_stock.sort(key=lambda x: x.expiry_date)

        return InventoryAlertsResponse(
            low_stock=low_stock,
            expiring_soon=expiring_soon,
            expired_with_stock=expired_with_stock,
        )

    async def reserve_hub_stock_in_tx(
        self,
        *,
        medicine_id: uuid.UUID,
        quantity: int,
        order_id: uuid.UUID,
        order_item_id: uuid.UUID,
        actor_user_id: uuid.UUID | None = None,
        fulfilment_id: uuid.UUID | None = None,
        ttl_minutes: int = 30,
    ) -> list[InventoryReservation]:
        """Atomically lock and reserve eligible Hub batches in FEFO order inside caller tx."""
        if quantity <= 0:
            raise MediBridgeError("Reservation quantity must be positive.")

        today = _today_utc()
        candidates = await self.repo.lock_eligible_hub_batches_fefo(
            medicine_id=medicine_id, today=today
        )
        total_avail = sum(c.total_quantity - c.reserved_quantity for c in candidates)
        if total_avail < quantity:
            raise InsufficientStockError(
                "Insufficient unexpired Hub stock for requested medicine.",
                details={
                    "medicine_id": str(medicine_id),
                    "requested": quantity,
                    "available": total_avail,
                },
            )

        remaining = quantity
        reservations: list[InventoryReservation] = []
        expires_at = utc_now() + timedelta(minutes=ttl_minutes)

        for inv in candidates:
            if remaining == 0:
                break
            avail = inv.total_quantity - inv.reserved_quantity
            if avail <= 0:
                continue
            take = min(avail, remaining)
            inv.reserved_quantity += take
            remaining -= take

            res = InventoryReservation(
                source_type="HUB",
                hub_inventory_id=inv.id,
                batch_id=inv.batch_id,
                order_id=order_id,
                order_item_id=order_item_id,
                fulfilment_id=fulfilment_id,
                quantity=take,
                status="ACTIVE",
                expires_at=expires_at,
            )
            self.db.add(res)
            reservations.append(res)

            self.db.add(
                InventoryMovement(
                    source_type="HUB",
                    inventory_location_id=inv.location_id,
                    medicine_id=inv.medicine_id,
                    batch_id=inv.batch_id,
                    movement_type="RESERVE",
                    quantity_delta=0,
                    reserved_delta=take,
                    balance_total_after=inv.total_quantity,
                    balance_reserved_after=inv.reserved_quantity,
                    reference_type="ORDER",
                    reference_id=order_id,
                    actor_user_id=actor_user_id,
                    notes=f"Reserved {take} unit(s) FEFO for order {order_id}",
                )
            )

        await self.db.flush()
        return reservations

    async def expire_stale_reservations_in_tx(self) -> int:
        """Release overdue ACTIVE holds not owned by actively preparing/dispatched packages."""
        from app.modules.fulfilment.models import Fulfilment
        from app.modules.partners.inventory_models import PartnerInventory

        now = utc_now()
        stmt = (
            select(InventoryReservation)
            .where(
                InventoryReservation.status == "ACTIVE",
                InventoryReservation.expires_at.is_not(None),
                InventoryReservation.expires_at <= now,
            )
            .order_by(InventoryReservation.id.asc())
            .with_for_update()
        )
        stale_rows = list((await self.db.execute(stmt)).scalars().all())
        if not stale_rows:
            return 0

        ful_ids = list({r.fulfilment_id for r in stale_rows if r.fulfilment_id is not None})
        ful_statuses: dict[uuid.UUID, str] = {}
        if ful_ids:
            ful_rows = (
                await self.db.execute(
                    select(Fulfilment.id, Fulfilment.status).where(Fulfilment.id.in_(ful_ids))
                )
            ).all()
            ful_statuses = {fid: fst for fid, fst in ful_rows}

        protected = {
            "STOCK_RESERVED",
            "PREPARING",
            "READY_FOR_PICKUP",
            "PICKED_UP",
            "OUT_FOR_DELIVERY",
            "DELIVERED",
        }
        released = 0
        for res in stale_rows:
            if res.fulfilment_id and ful_statuses.get(res.fulfilment_id) in protected:
                continue
            if res.hub_inventory_id is not None:
                inv = await self.repo.get_hub_inventory_by_id(res.hub_inventory_id, for_update=True)
                if inv is not None and inv.reserved_quantity >= res.quantity:
                    inv.reserved_quantity -= res.quantity
                    self.db.add(
                        InventoryMovement(
                            source_type="HUB",
                            inventory_location_id=inv.location_id,
                            medicine_id=inv.medicine_id,
                            batch_id=inv.batch_id,
                            movement_type="RELEASE",
                            quantity_delta=0,
                            reserved_delta=-res.quantity,
                            balance_total_after=inv.total_quantity,
                            balance_reserved_after=inv.reserved_quantity,
                            reference_type="RESERVATION_EXPIRED",
                            reference_id=res.id,
                            notes="Expired unconfirmed inventory reservation released",
                        )
                    )
            elif res.partner_inventory_id is not None:
                pinv = (
                    await self.db.execute(
                        select(PartnerInventory)
                        .where(PartnerInventory.id == res.partner_inventory_id)
                        .with_for_update()
                    )
                ).scalar_one_or_none()
                if pinv is not None and pinv.reserved_quantity >= res.quantity:
                    pinv.reserved_quantity -= res.quantity
                    self.db.add(
                        InventoryMovement(
                            source_type="PARTNER",
                            inventory_location_id=pinv.location_id,
                            medicine_id=pinv.medicine_id,
                            batch_id=pinv.batch_id,
                            movement_type="RELEASE",
                            quantity_delta=0,
                            reserved_delta=-res.quantity,
                            balance_total_after=pinv.total_quantity,
                            balance_reserved_after=pinv.reserved_quantity,
                            reference_type="RESERVATION_EXPIRED",
                            reference_id=res.id,
                            notes="Expired partner inventory reservation released",
                        )
                    )
            res.status = "EXPIRED"
            res.released_at = now
            released += 1

        if released:
            await self.db.flush()
        return released

    async def release_order_reservations_in_tx(
        self,
        *,
        order_id: uuid.UUID,
        actor_user_id: uuid.UUID | None = None,
        reason: str = "Order cancelled / released",
    ) -> int:
        """Release all ACTIVE Hub and Partner reservations for an order inside caller transaction."""
        from app.modules.partners.inventory_models import PartnerInventory

        reservations = await self.repo.get_active_reservations_for_order(
            order_id, for_update=True
        )
        released_count = 0
        now = utc_now()
        for res in reservations:
            if res.hub_inventory_id is not None:
                inv = await self.repo.get_hub_inventory_by_id(
                    res.hub_inventory_id, for_update=True
                )
                if inv is not None and inv.reserved_quantity >= res.quantity:
                    inv.reserved_quantity -= res.quantity
                    self.db.add(
                        InventoryMovement(
                            source_type="HUB",
                            inventory_location_id=inv.location_id,
                            medicine_id=inv.medicine_id,
                            batch_id=inv.batch_id,
                            movement_type="RELEASE",
                            quantity_delta=0,
                            reserved_delta=-res.quantity,
                            balance_total_after=inv.total_quantity,
                            balance_reserved_after=inv.reserved_quantity,
                            reference_type="ORDER",
                            reference_id=order_id,
                            actor_user_id=actor_user_id,
                            notes=reason,
                        )
                    )
            elif res.partner_inventory_id is not None:
                pinv = (
                    await self.db.execute(
                        select(PartnerInventory)
                        .where(PartnerInventory.id == res.partner_inventory_id)
                        .with_for_update()
                    )
                ).scalar_one_or_none()
                if pinv is not None and pinv.reserved_quantity >= res.quantity:
                    pinv.reserved_quantity -= res.quantity
                    self.db.add(
                        InventoryMovement(
                            source_type="PARTNER",
                            inventory_location_id=pinv.location_id,
                            medicine_id=pinv.medicine_id,
                            batch_id=pinv.batch_id,
                            movement_type="RELEASE",
                            quantity_delta=0,
                            reserved_delta=-res.quantity,
                            balance_total_after=pinv.total_quantity,
                            balance_reserved_after=pinv.reserved_quantity,
                            reference_type="ORDER",
                            reference_id=order_id,
                            actor_user_id=actor_user_id,
                            notes=reason,
                        )
                    )
            else:
                continue

            res.status = "RELEASED"
            res.released_at = now
            released_count += 1

        await self.db.flush()
        return released_count

    async def commit_reservation_deduction_in_tx(
        self,
        *,
        order_id: uuid.UUID,
        actor_user_id: uuid.UUID | None = None,
    ) -> int:
        """Deduct physical Hub stock when reserved items are picked up / dispatched."""
        reservations = await self.repo.get_active_reservations_for_order(
            order_id, for_update=True
        )
        committed = 0
        for res in reservations:
            if res.hub_inventory_id is None:
                continue
            inv = await self.repo.get_hub_inventory_by_id(
                res.hub_inventory_id, for_update=True
            )
            if inv is None or inv.reserved_quantity < res.quantity or inv.total_quantity < res.quantity:
                raise ConflictError("Reservation invariant mismatch during stock deduction.")
            inv.reserved_quantity -= res.quantity
            inv.total_quantity -= res.quantity
            res.status = "COMMITTED"
            self.db.add(
                InventoryMovement(
                    source_type="HUB",
                    inventory_location_id=inv.location_id,
                    medicine_id=inv.medicine_id,
                    batch_id=inv.batch_id,
                    movement_type="DEDUCT",
                    quantity_delta=-res.quantity,
                    reserved_delta=-res.quantity,
                    balance_total_after=inv.total_quantity,
                    balance_reserved_after=inv.reserved_quantity,
                    reference_type="ORDER",
                    reference_id=order_id,
                    actor_user_id=actor_user_id,
                    notes=f"Dispatched {res.quantity} unit(s) for order {order_id}",
                )
            )
            committed += 1

        await self.db.flush()
        return committed

    async def commit_fulfilment_deduction_in_tx(
        self,
        *,
        fulfilment_id: uuid.UUID,
        actor_user_id: uuid.UUID | None = None,
    ) -> int:
        """Deduct physical Hub stock when a specific Hub fulfilment package is picked up."""
        stmt = (
            select(InventoryReservation)
            .where(
                InventoryReservation.fulfilment_id == fulfilment_id,
                InventoryReservation.source_type == "HUB",
                InventoryReservation.status == "ACTIVE",
            )
            .order_by(InventoryReservation.id.asc())
            .with_for_update()
        )
        reservations = list((await self.db.execute(stmt)).scalars().all())
        committed = 0
        for res in reservations:
            if res.hub_inventory_id is None:
                continue
            inv = await self.repo.get_hub_inventory_by_id(
                res.hub_inventory_id, for_update=True
            )
            if (
                inv is None
                or inv.reserved_quantity < res.quantity
                or inv.total_quantity < res.quantity
            ):
                raise ConflictError("Reservation invariant mismatch during Hub pickup.")
            inv.reserved_quantity -= res.quantity
            inv.total_quantity -= res.quantity
            res.status = "COMMITTED"
            self.db.add(
                InventoryMovement(
                    source_type="HUB",
                    inventory_location_id=inv.location_id,
                    medicine_id=inv.medicine_id,
                    batch_id=inv.batch_id,
                    movement_type="DEDUCT",
                    quantity_delta=-res.quantity,
                    reserved_delta=-res.quantity,
                    balance_total_after=inv.total_quantity,
                    balance_reserved_after=inv.reserved_quantity,
                    reference_type="FULFILMENT",
                    reference_id=fulfilment_id,
                    actor_user_id=actor_user_id,
                    notes=f"Picked up Hub package {fulfilment_id}",
                )
            )
            committed += 1

        await self.db.flush()
        return committed
