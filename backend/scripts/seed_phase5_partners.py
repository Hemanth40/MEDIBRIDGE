"""Idempotent development seed for verified Partner Pharmacies and partner stock."""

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
from app.core.permissions import RoleCode
from app.core.security import hash_password
from app.modules.auth.models import User
from app.modules.auth.repository import AuthRepository
from app.modules.inventory.models import InventoryLocation, MedicineBatch
from app.modules.medicines.models import Medicine
from app.modules.partners.inventory_models import PartnerInventory
from app.modules.partners.models import PartnerPharmacy

PARTNER_SEEDS = [
    {
        "email": "ganesh.pharmacy@medibridge.app",
        "phone": "+919000000101",
        "owner_name": "Ramesh Shetty",
        "pharmacy_name": "Sri Ganesh Medicals",
        "legal_entity_name": "Sri Ganesh Healthcare LLP",
        "drug_license_number": "KA-BLR-DL-2026-201",
        "address_line1": "42 MG Road",
        "city": "Bengaluru",
        "state": "Karnataka",
        "postal_code": "560001",
        "latitude": Decimal("12.975600"),
        "longitude": Decimal("77.606600"),
        "stock": [
            ("MED-CET-10", "SGM-CET-01", 40, Decimal("54.00")),
            ("MED-AZI-500", "SGM-AZI-01", 25, Decimal("115.00")),
        ],
    },
    {
        "email": "healthplus.pharmacy@medibridge.app",
        "phone": "+919000000102",
        "owner_name": "Kavitha Nair",
        "pharmacy_name": "HealthPlus Chemists",
        "legal_entity_name": "HealthPlus Retail Pvt Ltd",
        "drug_license_number": "KA-BLR-DL-2026-202",
        "address_line1": "88 Koramangala 4th Block",
        "city": "Bengaluru",
        "state": "Karnataka",
        "postal_code": "560034",
        "latitude": Decimal("12.935200"),
        "longitude": Decimal("77.624500"),
        "stock": [
            ("MED-CET-10", "HP-CET-01", 30, Decimal("55.00")),
            ("MED-AZI-500", "HP-AZI-01", 20, Decimal("118.00")),
            ("MED-PARA-500", "HP-PARA-01", 60, Decimal("27.50")),
        ],
    },
]


async def seed_partners() -> None:
    async with AsyncSessionLocal() as db:
        repo = AuthRepository(db)
        roles = await repo.ensure_roles_seeded()
        today = utc_now().date()
        seeded_count = 0

        for pdata in PARTNER_SEEDS:
            user = (
                await db.execute(select(User).where(User.email == pdata["email"]))
            ).scalar_one_or_none()
            if user is None:
                user = User(
                    email=pdata["email"],
                    phone=pdata["phone"],
                    full_name=pdata["owner_name"],
                    password_hash=hash_password("PartnerPass123"),
                    is_active=True,
                    is_verified=True,
                )
                await repo.create_user(user)
                await repo.assign_role(
                    user_id=user.id,
                    role_id=roles[RoleCode.PARTNER_PHARMACY.value].id,
                )

            partner = (
                await db.execute(
                    select(PartnerPharmacy).where(
                        PartnerPharmacy.owner_user_id == user.id
                    )
                )
            ).scalar_one_or_none()
            if partner is None:
                partner = PartnerPharmacy(
                    owner_user_id=user.id,
                    pharmacy_name=pdata["pharmacy_name"],
                    legal_entity_name=pdata["legal_entity_name"],
                    drug_license_number=pdata["drug_license_number"],
                    contact_phone=pdata["phone"],
                    contact_email=pdata["email"],
                    address_line1=pdata["address_line1"],
                    city=pdata["city"],
                    state=pdata["state"],
                    postal_code=pdata["postal_code"],
                    latitude=pdata["latitude"],
                    longitude=pdata["longitude"],
                    verification_status="APPROVED",
                    operating_status="OPEN",
                    verified_at=utc_now(),
                )
                db.add(partner)
                await db.flush()
                seeded_count += 1

            loc = (
                await db.execute(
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
                    address=f"{partner.address_line1}, {partner.city}",
                    latitude=partner.latitude,
                    longitude=partner.longitude,
                    is_active=True,
                )
                db.add(loc)
                await db.flush()

            for sku, batch_no, qty, price in pdata["stock"]:
                med = (
                    await db.execute(select(Medicine).where(Medicine.sku == sku))
                ).scalar_one_or_none()
                if med is None:
                    continue
                batch = (
                    await db.execute(
                        select(MedicineBatch).where(
                            MedicineBatch.medicine_id == med.id,
                            MedicineBatch.batch_number == batch_no,
                            MedicineBatch.owner_location_id == loc.id,
                        )
                    )
                ).scalar_one_or_none()
                if batch is None:
                    batch = MedicineBatch(
                        medicine_id=med.id,
                        owner_location_id=loc.id,
                        batch_number=batch_no,
                        manufactured_date=today - timedelta(days=30),
                        expiry_date=today + timedelta(days=365),
                    )
                    db.add(batch)
                    await db.flush()

                pinv = (
                    await db.execute(
                        select(PartnerInventory).where(
                            PartnerInventory.partner_pharmacy_id == partner.id,
                            PartnerInventory.medicine_id == med.id,
                            PartnerInventory.batch_id == batch.id,
                        )
                    )
                ).scalar_one_or_none()
                if pinv is None:
                    db.add(
                        PartnerInventory(
                            partner_pharmacy_id=partner.id,
                            location_id=loc.id,
                            medicine_id=med.id,
                            batch_id=batch.id,
                            total_quantity=qty,
                            reserved_quantity=0,
                            partner_price=price,
                            is_available=True,
                        )
                    )

        await db.commit()
        print(f"Partner pharmacy seed complete. Added {seeded_count} partner storefronts with batch stock.")


if __name__ == "__main__":
    asyncio.run(seed_partners())
