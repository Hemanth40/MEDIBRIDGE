"""Database access and row-locking queries for Hub inventory."""

from datetime import date
from decimal import Decimal
import uuid

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.inventory.models import (
    HubInventory,
    InventoryLocation,
    InventoryMovement,
    InventoryReservation,
    MedicineBatch,
)
from app.modules.medicines.models import Medicine

DEFAULT_HUB_CODE = "HUB-BLR-01"


class InventoryRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_or_create_default_hub(self) -> InventoryLocation:
        stmt = select(InventoryLocation).where(
            InventoryLocation.location_type == "HUB",
            InventoryLocation.is_active.is_(True),
        )
        hub = (await self.db.execute(stmt)).scalars().first()
        if hub is None:
            hub = InventoryLocation(
                id=uuid.UUID("22222222-2222-4222-8222-222222222201"),
                location_type="HUB",
                partner_pharmacy_id=None,
                code=DEFAULT_HUB_CODE,
                name="MediBridge Central Hub Bengaluru",
                address="100 Feet Road, Indiranagar, Bengaluru, Karnataka 560038",
                latitude=Decimal("12.978369"),
                longitude=Decimal("77.640836"),
                is_active=True,
            )
            self.db.add(hub)
            await self.db.flush()
        return hub

    async def get_medicine(self, medicine_id: uuid.UUID) -> Medicine | None:
        return (
            await self.db.execute(select(Medicine).where(Medicine.id == medicine_id))
        ).scalar_one_or_none()

    async def get_or_create_batch(
        self,
        *,
        medicine_id: uuid.UUID,
        batch_number: str,
        manufactured_date: date | None,
        expiry_date: date,
        owner_location_id: uuid.UUID | None = None,
    ) -> MedicineBatch:
        norm_batch = batch_number.strip().upper()
        stmt = select(MedicineBatch).where(
            MedicineBatch.medicine_id == medicine_id,
            MedicineBatch.batch_number == norm_batch,
            MedicineBatch.owner_location_id == owner_location_id,
        )
        batch = (await self.db.execute(stmt)).scalar_one_or_none()
        if batch is None:
            batch = MedicineBatch(
                medicine_id=medicine_id,
                owner_location_id=owner_location_id,
                batch_number=norm_batch,
                manufactured_date=manufactured_date,
                expiry_date=expiry_date,
            )
            self.db.add(batch)
            await self.db.flush()
        return batch

    async def get_hub_inventory_row(
        self,
        *,
        location_id: uuid.UUID,
        medicine_id: uuid.UUID,
        batch_id: uuid.UUID,
        for_update: bool = False,
    ) -> HubInventory | None:
        stmt = select(HubInventory).where(
            HubInventory.location_id == location_id,
            HubInventory.medicine_id == medicine_id,
            HubInventory.batch_id == batch_id,
        )
        if for_update:
            stmt = stmt.with_for_update()
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_hub_inventory_by_id(
        self, hub_inventory_id: uuid.UUID, *, for_update: bool = False
    ) -> HubInventory | None:
        stmt = (
            select(HubInventory)
            .options(selectinload(HubInventory.batch), selectinload(HubInventory.location))
            .where(HubInventory.id == hub_inventory_id)
        )
        if for_update:
            stmt = stmt.with_for_update()
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def lock_eligible_hub_batches_fefo(
        self,
        *,
        medicine_id: uuid.UUID,
        today: date,
    ) -> list[HubInventory]:
        """Select eligible unexpired non-recalled Hub inventory rows ordered by FEFO + id."""
        stmt = (
            select(HubInventory)
            .join(MedicineBatch, HubInventory.batch_id == MedicineBatch.id)
            .join(InventoryLocation, HubInventory.location_id == InventoryLocation.id)
            .options(selectinload(HubInventory.batch))
            .where(
                HubInventory.medicine_id == medicine_id,
                InventoryLocation.location_type == "HUB",
                InventoryLocation.is_active.is_(True),
                MedicineBatch.is_recalled.is_(False),
                MedicineBatch.expiry_date > today,
                (HubInventory.total_quantity - HubInventory.reserved_quantity) > 0,
            )
            .order_by(MedicineBatch.expiry_date.asc(), HubInventory.id.asc())
            .with_for_update()
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def list_hub_inventory_rows(
        self, *, medicine_id: uuid.UUID | None = None
    ) -> list[tuple[HubInventory, Medicine, MedicineBatch, InventoryLocation]]:
        stmt = (
            select(HubInventory, Medicine, MedicineBatch, InventoryLocation)
            .join(Medicine, HubInventory.medicine_id == Medicine.id)
            .join(MedicineBatch, HubInventory.batch_id == MedicineBatch.id)
            .join(InventoryLocation, HubInventory.location_id == InventoryLocation.id)
            .order_by(Medicine.brand_name.asc(), MedicineBatch.expiry_date.asc())
        )
        if medicine_id is not None:
            stmt = stmt.where(HubInventory.medicine_id == medicine_id)
        return list((await self.db.execute(stmt)).all())

    async def list_movements(
        self, *, medicine_id: uuid.UUID | None = None, limit: int = 100
    ) -> list[InventoryMovement]:
        stmt = (
            select(InventoryMovement)
            .order_by(desc(InventoryMovement.created_at))
            .limit(limit)
        )
        if medicine_id is not None:
            stmt = stmt.where(InventoryMovement.medicine_id == medicine_id)
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_active_reservations_for_order(
        self, order_id: uuid.UUID, *, for_update: bool = False
    ) -> list[InventoryReservation]:
        stmt = (
            select(InventoryReservation)
            .where(
                InventoryReservation.order_id == order_id,
                InventoryReservation.status == "ACTIVE",
            )
            .order_by(InventoryReservation.id.asc())
        )
        if for_update:
            stmt = stmt.with_for_update()
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_hub_available_map(
        self, medicine_ids: list[uuid.UUID], *, today: date
    ) -> dict[uuid.UUID, int]:
        if not medicine_ids:
            return {}
        stmt = (
            select(
                HubInventory.medicine_id,
                func.coalesce(
                    func.sum(HubInventory.total_quantity - HubInventory.reserved_quantity),
                    0,
                ),
            )
            .join(MedicineBatch, HubInventory.batch_id == MedicineBatch.id)
            .join(InventoryLocation, HubInventory.location_id == InventoryLocation.id)
            .where(
                HubInventory.medicine_id.in_(medicine_ids),
                InventoryLocation.location_type == "HUB",
                InventoryLocation.is_active.is_(True),
                MedicineBatch.is_recalled.is_(False),
                MedicineBatch.expiry_date > today,
            )
            .group_by(HubInventory.medicine_id)
        )
        rows = (await self.db.execute(stmt)).all()
        return {med_id: int(qty) for med_id, qty in rows}
