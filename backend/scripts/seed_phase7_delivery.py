"""Idempotent development seed for verified online Delivery Partner account."""

import asyncio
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
from app.modules.deliveries.models import DeliveryPartner


async def seed_delivery_partner() -> None:
    async with AsyncSessionLocal() as db:
        repo = AuthRepository(db)
        roles = await repo.ensure_roles_seeded()

        email = "ravi.rider@medibridge.app"
        user = (
            await db.execute(select(User).where(User.email == email))
        ).scalar_one_or_none()
        if user is None:
            user = User(
                email=email,
                phone="+919000000201",
                full_name="Ravi Kumar",
                password_hash=hash_password("RiderPass123"),
                is_active=True,
                is_verified=True,
            )
            await repo.create_user(user)
            await repo.assign_role(
                user_id=user.id,
                role_id=roles[RoleCode.DELIVERY_PARTNER.value].id,
            )

        driver = (
            await db.execute(
                select(DeliveryPartner).where(DeliveryPartner.user_id == user.id)
            )
        ).scalar_one_or_none()
        if driver is None:
            driver = DeliveryPartner(
                user_id=user.id,
                vehicle_type="SCOOTER",
                vehicle_registration="KA-01-MB-4042",
                driving_license_number="KA01-2026-DRV-901",
                verification_status="APPROVED",
                availability_status="ONLINE",
                current_latitude=Decimal("12.976500"),
                current_longitude=Decimal("77.638000"),
                last_location_at=utc_now(),
                verified_at=utc_now(),
            )
            db.add(driver)
        else:
            driver.verification_status = "APPROVED"
            driver.availability_status = "ONLINE"
            driver.verified_at = driver.verified_at or utc_now()

        await db.commit()
        print("Phase 7 seed ready: ravi.rider@medibridge.app / RiderPass123 (APPROVED, ONLINE)")


if __name__ == "__main__":
    asyncio.run(seed_delivery_partner())
