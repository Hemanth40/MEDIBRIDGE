"""Idempotent development Hub inventory seed script for Phase 4."""

import asyncio
from datetime import timedelta
from decimal import Decimal
import sys
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import select

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))
load_dotenv(BACKEND_DIR / ".env")

import app.core.models_registry  # noqa: F401
from app.core.database import AsyncSessionLocal, utc_now
from app.modules.inventory.models import (
    HubInventory,
    InventoryMovement,
    MedicineBatch,
)
from app.modules.inventory.repository import InventoryRepository
from app.modules.medicines.models import Medicine

SEED_HUB_STOCK = [
    ("MED-PARA-500", "BATCH-DOLO-26A", 340, 400, Decimal("18.50"), 40),
    ("MED-AMOX-500", "BATCH-MOX-26B", 120, 300, Decimal("88.00"), 25),
    ("MED-MET-500", "BATCH-GLY-26C", 80, 240, Decimal("32.00"), 20),
    ("MED-PAN-40", "BATCH-PAN-26D", 15, 180, Decimal("102.00"), 25),  # Low stock alert!
    ("MED-COUGH-100", "BATCH-ASC-26E", 45, 200, Decimal("70.00"), 15),
    ("MED-ORS-21", "BATCH-ORS-SOON", 60, 18, Decimal("14.00"), 20),  # Expiring within 30d!
    # MED-CET-10 & MED-AZI-500 intentionally left at 0 at Central Hub for Partner sourcing!
]


async def seed_hub() -> None:
    async with AsyncSessionLocal() as db:
        repo = InventoryRepository(db)
        hub = await repo.get_or_create_default_hub()
        today = utc_now().date()
        added = 0

        for sku, batch_no, qty, days_to_exp, unit_cost, threshold in SEED_HUB_STOCK:
            med = (
                await db.execute(select(Medicine).where(Medicine.sku == sku))
            ).scalar_one_or_none()
            if med is None:
                continue

            exp_date = today + timedelta(days=days_to_exp)
            batch = (
                await db.execute(
                    select(MedicineBatch).where(
                        MedicineBatch.medicine_id == med.id,
                        MedicineBatch.batch_number == batch_no,
                        MedicineBatch.owner_location_id == hub.id,
                    )
                )
            ).scalar_one_or_none()
            if batch is None:
                batch = MedicineBatch(
                    medicine_id=med.id,
                    owner_location_id=hub.id,
                    batch_number=batch_no,
                    manufactured_date=today - timedelta(days=60),
                    expiry_date=exp_date,
                    is_recalled=False,
                )
                db.add(batch)
                await db.flush()

            existing_inv = await repo.get_hub_inventory_row(
                location_id=hub.id,
                medicine_id=med.id,
                batch_id=batch.id,
            )
            if existing_inv is None:
                inv = HubInventory(
                    location_id=hub.id,
                    medicine_id=med.id,
                    batch_id=batch.id,
                    total_quantity=qty,
                    reserved_quantity=0,
                    reorder_threshold=threshold,
                    unit_cost=unit_cost,
                )
                db.add(inv)
                await db.flush()
                db.add(
                    InventoryMovement(
                        source_type="HUB",
                        inventory_location_id=hub.id,
                        medicine_id=med.id,
                        batch_id=batch.id,
                        movement_type="STOCK_IN",
                        quantity_delta=qty,
                        reserved_delta=0,
                        balance_total_after=qty,
                        balance_reserved_after=0,
                        reference_type="SEED",
                        notes=f"Initial Hub batch seed {batch_no}",
                    )
                )
                added += 1

        await db.commit()
        print(f"Hub inventory seed complete at {hub.code}. Added {added} batch stock records.")


if __name__ == "__main__":
    asyncio.run(seed_hub())
