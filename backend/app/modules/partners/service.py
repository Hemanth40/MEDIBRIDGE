"""Partner pharmacy operations, verification, and separate partner inventory service."""

from datetime import date, timedelta
from decimal import Decimal
import uuid

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit import record_audit_log
from app.core.database import utc_now
from app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    MediBridgeError,
    NotFoundError,
)
from app.core.permissions import CurrentPrincipal
from app.modules.auth.models import User
from app.modules.fulfilment.models import Fulfilment
from app.modules.inventory.models import (
    InventoryLocation,
    InventoryMovement,
    InventoryReservation,
    MedicineBatch,
)
from app.modules.inventory.schemas import InventoryMovementOut
from app.modules.medicines.models import Medicine
from app.modules.partners.inventory_models import PartnerInventory
from app.modules.partners.models import PartnerPharmacy
from app.modules.partners.schemas import (
    PartnerDashboardOut,
    PartnerInventoryCreate,
    PartnerInventoryItemOut,
    PartnerInventoryUpdate,
    PartnerOperatingStatusUpdate,
    PartnerPharmacyOut,
    PartnerVerificationAction,
)
from app.modules.procurement.models import ProcurementRequest


def _today_utc() -> date:
    return utc_now().date()


class PartnerService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_partner_for_user(
        self, user_id: uuid.UUID, *, require_approved: bool = False
    ) -> PartnerPharmacy:
        partner = (
            await self.db.execute(
                select(PartnerPharmacy).where(PartnerPharmacy.owner_user_id == user_id)
            )
        ).scalar_one_or_none()
        if partner is None:
            raise NotFoundError("Partner pharmacy profile not found.")
        if require_approved and partner.verification_status != "APPROVED":
            raise AuthorizationError(
                f"Partner pharmacy is {partner.verification_status}. Administrator verification is required."
            )
        return partner

    async def ensure_partner_location(
        self, partner: PartnerPharmacy
    ) -> InventoryLocation:
        loc = (
            await self.db.execute(
                select(InventoryLocation).where(
                    InventoryLocation.partner_pharmacy_id == partner.id
                )
            )
        ).scalar_one_or_none()
        if loc is None:
            loc = InventoryLocation(
                location_type="PARTNER",
                partner_pharmacy_id=partner.id,
                code=f"PARTNER-{str(partner.id)[:8].upper()}",
                name=partner.pharmacy_name,
                address=f"{partner.address_line1}, {partner.city}, {partner.state} {partner.postal_code}",
                latitude=partner.latitude,
                longitude=partner.longitude,
                is_active=(partner.verification_status == "APPROVED"),
            )
            self.db.add(loc)
            await self.db.flush()
        return loc

    async def verify_partner(
        self,
        admin: CurrentPrincipal,
        partner_id: uuid.UUID,
        payload: PartnerVerificationAction,
    ) -> PartnerPharmacyOut:
        partner = (
            await self.db.execute(
                select(PartnerPharmacy).where(PartnerPharmacy.id == partner_id)
            )
        ).scalar_one_or_none()
        if partner is None:
            raise NotFoundError("Partner pharmacy not found.")

        before = {"verification_status": partner.verification_status}
        partner.verification_status = payload.decision
        partner.verified_by = admin.user_id
        partner.verified_at = utc_now()
        partner.rejection_reason = payload.reason

        if payload.decision != "APPROVED":
            partner.operating_status = "CLOSED"
        else:
            if partner.operating_status == "CLOSED":
                partner.operating_status = "OPEN"

        loc = await self.ensure_partner_location(partner)
        loc.is_active = payload.decision == "APPROVED"

        owner = (
            await self.db.execute(
                select(User).where(User.id == partner.owner_user_id)
            )
        ).scalar_one_or_none()
        if owner is not None:
            owner.is_verified = payload.decision == "APPROVED"

        await record_audit_log(
            self.db,
            actor_user_id=admin.user_id,
            actor_role=admin.active_role.value,
            action="PARTNER_VERIFICATION_UPDATED",
            resource_type="partner_pharmacy",
            resource_id=str(partner.id),
            before_state=before,
            after_state={
                "verification_status": payload.decision,
                "reason": payload.reason,
            },
        )
        await self.db.commit()
        await self.db.refresh(partner)
        return PartnerPharmacyOut.model_validate(partner)

    async def update_operating_status(
        self,
        principal: CurrentPrincipal,
        payload: PartnerOperatingStatusUpdate,
    ) -> PartnerPharmacyOut:
        partner = await self.get_partner_for_user(
            principal.user_id, require_approved=True
        )
        partner.operating_status = payload.operating_status
        await record_audit_log(
            self.db,
            actor_user_id=principal.user_id,
            actor_role=principal.active_role.value,
            action="PARTNER_OPERATING_STATUS_UPDATED",
            resource_type="partner_pharmacy",
            resource_id=str(partner.id),
            after_state={"operating_status": partner.operating_status},
        )
        await self.db.commit()
        await self.db.refresh(partner)
        return PartnerPharmacyOut.model_validate(partner)

    async def get_dashboard(
        self, principal: CurrentPrincipal
    ) -> PartnerDashboardOut:
        partner = await self.get_partner_for_user(principal.user_id)

        req_rows = (
            await self.db.execute(
                select(ProcurementRequest.status, func.count(ProcurementRequest.id))
                .where(ProcurementRequest.partner_pharmacy_id == partner.id)
                .group_by(ProcurementRequest.status)
            )
        ).all()
        counts = {status: int(cnt) for status, cnt in req_rows}

        inv_rows = (
            await self.db.execute(
                select(PartnerInventory)
                .options(selectinload(PartnerInventory.batch))
                .where(PartnerInventory.partner_pharmacy_id == partner.id)
            )
        ).scalars().all()
        today = _today_utc()
        total_avail = sum(
            (i.total_quantity - i.reserved_quantity)
            for i in inv_rows
            if i.is_available
            and i.batch is not None
            and not i.batch.is_recalled
            and i.batch.expiry_date > today
        )

        prep_count = (
            await self.db.execute(
                select(func.count(Fulfilment.id)).where(
                    Fulfilment.partner_pharmacy_id == partner.id,
                    Fulfilment.status.in_(["PREPARING", "READY_FOR_PICKUP"]),
                )
            )
        ).scalar_one()

        return PartnerDashboardOut(
            partner_id=partner.id,
            pharmacy_name=partner.pharmacy_name,
            verification_status=partner.verification_status,
            operating_status=partner.operating_status,
            incoming_requests=counts.get("SENT_TO_PARTNER", 0),
            accepted_requests=counts.get("ACCEPTED", 0)
            + counts.get("STOCK_RESERVED", 0),
            pending_preparation=int(prep_count or 0),
            completed_handovers=counts.get("PICKED_UP", 0)
            + counts.get("COMPLETED", 0),
            inventory_batches=len(inv_rows),
            total_available_units=total_avail,
        )

    async def list_inventory(
        self, principal: CurrentPrincipal
    ) -> list[PartnerInventoryItemOut]:
        partner = await self.get_partner_for_user(principal.user_id)
        today = _today_utc()
        stmt = (
            select(PartnerInventory, Medicine, MedicineBatch)
            .join(Medicine, PartnerInventory.medicine_id == Medicine.id)
            .join(MedicineBatch, PartnerInventory.batch_id == MedicineBatch.id)
            .where(PartnerInventory.partner_pharmacy_id == partner.id)
            .order_by(Medicine.brand_name.asc(), MedicineBatch.expiry_date.asc())
        )
        rows = (await self.db.execute(stmt)).all()
        return [
            PartnerInventoryItemOut(
                id=pinv.id,
                partner_pharmacy_id=pinv.partner_pharmacy_id,
                location_id=pinv.location_id,
                medicine_id=med.id,
                sku=med.sku,
                brand_name=med.brand_name,
                generic_name=med.generic_name,
                strength=med.strength,
                batch_id=batch.id,
                batch_number=batch.batch_number,
                expiry_date=batch.expiry_date,
                is_recalled=batch.is_recalled,
                is_expired=batch.expiry_date <= today,
                total_quantity=pinv.total_quantity,
                reserved_quantity=pinv.reserved_quantity,
                available_quantity=pinv.total_quantity - pinv.reserved_quantity,
                partner_price=pinv.partner_price,
                is_available=pinv.is_available,
                updated_at=pinv.updated_at,
            )
            for pinv, med, batch in rows
        ]

    async def upsert_inventory(
        self, principal: CurrentPrincipal, payload: PartnerInventoryCreate
    ) -> PartnerInventoryItemOut:
        partner = await self.get_partner_for_user(
            principal.user_id, require_approved=True
        )
        today = _today_utc()
        if payload.expiry_date <= today:
            raise MediBridgeError(
                "Cannot add an already expired batch.",
                status_code=422,
                error_code="EXPIRED_BATCH_REJECTED",
            )

        med = (
            await self.db.execute(
                select(Medicine).where(Medicine.id == payload.medicine_id)
            )
        ).scalar_one_or_none()
        if med is None:
            raise NotFoundError("Medicine not found.")

        loc = await self.ensure_partner_location(partner)
        norm_batch = payload.batch_number.strip().upper()
        batch = (
            await self.db.execute(
                select(MedicineBatch).where(
                    MedicineBatch.medicine_id == med.id,
                    MedicineBatch.batch_number == norm_batch,
                    MedicineBatch.owner_location_id == loc.id,
                )
            )
        ).scalar_one_or_none()
        if batch is None:
            batch = MedicineBatch(
                medicine_id=med.id,
                owner_location_id=loc.id,
                batch_number=norm_batch,
                manufactured_date=payload.manufactured_date,
                expiry_date=payload.expiry_date,
            )
            self.db.add(batch)
            await self.db.flush()
        elif batch.expiry_date != payload.expiry_date:
            raise ConflictError(
                f"Batch {norm_batch} already exists for your pharmacy with expiry {batch.expiry_date}."
            )

        pinv = (
            await self.db.execute(
                select(PartnerInventory)
                .where(
                    PartnerInventory.partner_pharmacy_id == partner.id,
                    PartnerInventory.medicine_id == med.id,
                    PartnerInventory.batch_id == batch.id,
                )
                .with_for_update()
            )
        ).scalar_one_or_none()

        if pinv is None:
            pinv = PartnerInventory(
                partner_pharmacy_id=partner.id,
                location_id=loc.id,
                medicine_id=med.id,
                batch_id=batch.id,
                total_quantity=payload.quantity,
                reserved_quantity=0,
                partner_price=payload.partner_price,
                is_available=payload.is_available,
            )
            self.db.add(pinv)
            delta = payload.quantity
        else:
            delta = payload.quantity
            pinv.total_quantity += payload.quantity
            pinv.partner_price = payload.partner_price
            pinv.is_available = payload.is_available

        await self.db.flush()
        self.db.add(
            InventoryMovement(
                source_type="PARTNER",
                inventory_location_id=loc.id,
                medicine_id=med.id,
                batch_id=batch.id,
                movement_type="STOCK_IN",
                quantity_delta=delta,
                reserved_delta=0,
                balance_total_after=pinv.total_quantity,
                balance_reserved_after=pinv.reserved_quantity,
                reference_type="PARTNER_STOCK_IN",
                reference_id=partner.id,
                actor_user_id=principal.user_id,
                notes=f"Partner stock-in batch {batch.batch_number}",
            )
        )
        await self.db.commit()
        await self.db.refresh(pinv)
        return PartnerInventoryItemOut(
            id=pinv.id,
            partner_pharmacy_id=pinv.partner_pharmacy_id,
            location_id=pinv.location_id,
            medicine_id=med.id,
            sku=med.sku,
            brand_name=med.brand_name,
            generic_name=med.generic_name,
            strength=med.strength,
            batch_id=batch.id,
            batch_number=batch.batch_number,
            expiry_date=batch.expiry_date,
            is_recalled=batch.is_recalled,
            is_expired=batch.expiry_date <= today,
            total_quantity=pinv.total_quantity,
            reserved_quantity=pinv.reserved_quantity,
            available_quantity=pinv.total_quantity - pinv.reserved_quantity,
            partner_price=pinv.partner_price,
            is_available=pinv.is_available,
            updated_at=pinv.updated_at,
        )

    async def update_inventory_item(
        self,
        principal: CurrentPrincipal,
        pinv_id: uuid.UUID,
        payload: PartnerInventoryUpdate,
    ) -> PartnerInventoryItemOut:
        partner = await self.get_partner_for_user(
            principal.user_id, require_approved=True
        )
        pinv = (
            await self.db.execute(
                select(PartnerInventory)
                .options(selectinload(PartnerInventory.batch))
                .where(
                    PartnerInventory.id == pinv_id,
                    PartnerInventory.partner_pharmacy_id == partner.id,
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        if pinv is None:
            raise NotFoundError("Partner inventory item not found.")

        if payload.total_quantity is not None:
            if payload.total_quantity < pinv.reserved_quantity:
                raise ConflictError(
                    f"Cannot reduce quantity below reserved stock ({pinv.reserved_quantity})."
                )
            delta = payload.total_quantity - pinv.total_quantity
            pinv.total_quantity = payload.total_quantity
            if delta != 0:
                self.db.add(
                    InventoryMovement(
                        source_type="PARTNER",
                        inventory_location_id=pinv.location_id,
                        medicine_id=pinv.medicine_id,
                        batch_id=pinv.batch_id,
                        movement_type="ADJUST",
                        quantity_delta=delta,
                        reserved_delta=0,
                        balance_total_after=pinv.total_quantity,
                        balance_reserved_after=pinv.reserved_quantity,
                        reference_type="PARTNER_ADJUST",
                        reference_id=partner.id,
                        actor_user_id=principal.user_id,
                        notes="Partner inventory quantity update",
                    )
                )

        if payload.partner_price is not None:
            pinv.partner_price = payload.partner_price
        if payload.is_available is not None:
            pinv.is_available = payload.is_available

        await self.db.commit()
        await self.db.refresh(pinv)
        med = (
            await self.db.execute(
                select(Medicine).where(Medicine.id == pinv.medicine_id)
            )
        ).scalar_one()
        today = _today_utc()
        return PartnerInventoryItemOut(
            id=pinv.id,
            partner_pharmacy_id=pinv.partner_pharmacy_id,
            location_id=pinv.location_id,
            medicine_id=med.id,
            sku=med.sku,
            brand_name=med.brand_name,
            generic_name=med.generic_name,
            strength=med.strength,
            batch_id=pinv.batch.id,
            batch_number=pinv.batch.batch_number,
            expiry_date=pinv.batch.expiry_date,
            is_recalled=pinv.batch.is_recalled,
            is_expired=pinv.batch.expiry_date <= today,
            total_quantity=pinv.total_quantity,
            reserved_quantity=pinv.reserved_quantity,
            available_quantity=pinv.total_quantity - pinv.reserved_quantity,
            partner_price=pinv.partner_price,
            is_available=pinv.is_available,
            updated_at=pinv.updated_at,
        )

    async def reserve_partner_stock_in_tx(
        self,
        *,
        partner_pharmacy_id: uuid.UUID,
        medicine_id: uuid.UUID,
        quantity: int,
        order_id: uuid.UUID,
        order_item_id: uuid.UUID,
        fulfilment_id: uuid.UUID,
        actor_user_id: uuid.UUID | None,
    ) -> list[InventoryReservation]:
        """Lock and reserve eligible partner batches in FEFO order ONLY after partner confirmation."""
        today = _today_utc()
        stmt = (
            select(PartnerInventory)
            .join(MedicineBatch, PartnerInventory.batch_id == MedicineBatch.id)
            .where(
                PartnerInventory.partner_pharmacy_id == partner_pharmacy_id,
                PartnerInventory.medicine_id == medicine_id,
                PartnerInventory.is_available.is_(True),
                MedicineBatch.is_recalled.is_(False),
                MedicineBatch.expiry_date > today,
                (PartnerInventory.total_quantity - PartnerInventory.reserved_quantity) > 0,
            )
            .order_by(MedicineBatch.expiry_date.asc(), PartnerInventory.id.asc())
            .with_for_update()
        )
        candidates = list((await self.db.execute(stmt)).scalars().all())
        avail_sum = sum(c.total_quantity - c.reserved_quantity for c in candidates)
        if avail_sum < quantity:
            raise ConflictError(
                f"Partner has insufficient unexpired available stock ({avail_sum} < {quantity})."
            )

        remaining = quantity
        reservations: list[InventoryReservation] = []
        expires_at = utc_now() + timedelta(hours=6)

        for pinv in candidates:
            if remaining == 0:
                break
            avail = pinv.total_quantity - pinv.reserved_quantity
            if avail <= 0:
                continue
            take = min(avail, remaining)
            pinv.reserved_quantity += take
            remaining -= take

            res = InventoryReservation(
                source_type="PARTNER",
                hub_inventory_id=None,
                partner_inventory_id=pinv.id,
                batch_id=pinv.batch_id,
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
                    source_type="PARTNER",
                    inventory_location_id=pinv.location_id,
                    medicine_id=pinv.medicine_id,
                    batch_id=pinv.batch_id,
                    movement_type="RESERVE",
                    quantity_delta=0,
                    reserved_delta=take,
                    balance_total_after=pinv.total_quantity,
                    balance_reserved_after=pinv.reserved_quantity,
                    reference_type="FULFILMENT",
                    reference_id=fulfilment_id,
                    actor_user_id=actor_user_id,
                    notes="Partner confirmed and reserved stock",
                )
            )
        await self.db.flush()
        return reservations

    async def commit_partner_handover_in_tx(
        self,
        *,
        fulfilment_id: uuid.UUID,
        actor_user_id: uuid.UUID | None,
    ) -> int:
        """Deduct partner stock when physical handover to authorized rider completes."""
        stmt = (
            select(InventoryReservation)
            .where(
                InventoryReservation.fulfilment_id == fulfilment_id,
                InventoryReservation.source_type == "PARTNER",
                InventoryReservation.status == "ACTIVE",
            )
            .with_for_update()
        )
        reservations = list((await self.db.execute(stmt)).scalars().all())
        committed = 0
        for res in reservations:
            if res.partner_inventory_id is None:
                continue
            pinv = (
                await self.db.execute(
                    select(PartnerInventory)
                    .where(PartnerInventory.id == res.partner_inventory_id)
                    .with_for_update()
                )
            ).scalar_one_or_none()
            if (
                pinv is None
                or pinv.reserved_quantity < res.quantity
                or pinv.total_quantity < res.quantity
            ):
                raise ConflictError("Partner reservation invariant mismatch during handover.")
            pinv.reserved_quantity -= res.quantity
            pinv.total_quantity -= res.quantity
            res.status = "COMMITTED"
            self.db.add(
                InventoryMovement(
                    source_type="PARTNER",
                    inventory_location_id=pinv.location_id,
                    medicine_id=pinv.medicine_id,
                    batch_id=pinv.batch_id,
                    movement_type="DEDUCT",
                    quantity_delta=-res.quantity,
                    reserved_delta=-res.quantity,
                    balance_total_after=pinv.total_quantity,
                    balance_reserved_after=pinv.reserved_quantity,
                    reference_type="FULFILMENT",
                    reference_id=fulfilment_id,
                    actor_user_id=actor_user_id,
                    notes="Partner handed over package to authorized delivery partner",
                )
            )
            committed += 1
        await self.db.flush()
        return committed

    async def list_movements(
        self, principal: CurrentPrincipal, *, limit: int = 100
    ) -> list[InventoryMovementOut]:
        partner = await self.get_partner_for_user(principal.user_id)
        loc = await self.ensure_partner_location(partner)
        stmt = (
            select(InventoryMovement)
            .where(InventoryMovement.inventory_location_id == loc.id)
            .order_by(desc(InventoryMovement.created_at))
            .limit(limit)
        )
        rows = list((await self.db.execute(stmt)).scalars().all())
        return [InventoryMovementOut.model_validate(r) for r in rows]
