"""Database repository for prescriptions, extractions, items, and reviews."""

import uuid

from sqlalchemy import desc, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.auth.models import PharmacistProfile
from app.modules.customers.models import CustomerProfile
from app.modules.medicines.models import Medicine
from app.modules.orders.models import Order
from app.modules.prescriptions.models import (
    Prescription,
    PrescriptionExtraction,
    PrescriptionItem,
    PrescriptionReview,
)


class PrescriptionRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_customer_profile(self, user_id: uuid.UUID) -> CustomerProfile | None:
        stmt = select(CustomerProfile).where(CustomerProfile.user_id == user_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_pharmacist_profile(
        self, user_id: uuid.UUID
    ) -> PharmacistProfile | None:
        stmt = select(PharmacistProfile).where(PharmacistProfile.user_id == user_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_prescription(self, rx_id: uuid.UUID) -> Prescription | None:
        stmt = (
            select(Prescription)
            .options(
                selectinload(Prescription.extractions),
                selectinload(Prescription.items),
                selectinload(Prescription.reviews),
            )
            .where(Prescription.id == rx_id)
            .execution_options(populate_existing=True)
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def list_customer_prescriptions(
        self, customer_id: uuid.UUID
    ) -> list[Prescription]:
        stmt = (
            select(Prescription)
            .options(
                selectinload(Prescription.extractions),
                selectinload(Prescription.items),
                selectinload(Prescription.reviews),
            )
            .where(Prescription.customer_id == customer_id)
            .order_by(desc(Prescription.created_at))
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def list_review_queue(
        self, *, status: str | None = None
    ) -> list[Prescription]:
        stmt = (
            select(Prescription)
            .options(
                selectinload(Prescription.extractions),
                selectinload(Prescription.items),
                selectinload(Prescription.reviews),
            )
            .order_by(desc(Prescription.created_at))
        )
        if status:
            stmt = stmt.where(Prescription.status == status.upper())
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_medicines_by_ids(
        self, med_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, Medicine]:
        if not med_ids:
            return {}
        rows = (
            await self.db.execute(select(Medicine).where(Medicine.id.in_(med_ids)))
        ).scalars().all()
        return {m.id: m for m in rows}

    async def repoint_awaiting_orders(
        self, *, old_rx_id: uuid.UUID, new_rx_id: uuid.UUID
    ) -> None:
        stmt = (
            update(Order)
            .where(
                Order.prescription_id == old_rx_id,
                Order.status == "AWAITING_PHARMACIST",
            )
            .values(prescription_id=new_rx_id)
        )
        await self.db.execute(stmt)

    async def list_linked_awaiting_orders(self, rx_id: uuid.UUID) -> list[Order]:
        stmt = (
            select(Order)
            .options(selectinload(Order.items))
            .where(
                Order.prescription_id == rx_id,
                Order.status == "AWAITING_PHARMACIST",
            )
        )
        return list((await self.db.execute(stmt)).scalars().all())
