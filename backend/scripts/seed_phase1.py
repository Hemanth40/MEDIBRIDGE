"""CLI bootstrap script to seed canonical roles and an optional Admin/Pharmacist account."""

import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))
load_dotenv(BACKEND_DIR / ".env")

from sqlalchemy import select

from app.core.database import AsyncSessionLocal, utc_now
from app.core.permissions import RoleCode
from app.core.security import hash_password
from app.modules.auth.models import PharmacistProfile, User
from app.modules.auth.repository import AuthRepository


async def seed() -> None:
    async with AsyncSessionLocal() as db:
        repo = AuthRepository(db)
        roles_by_code = await repo.ensure_roles_seeded()

        admin_email = os.getenv("BOOTSTRAP_ADMIN_EMAIL", "").strip().lower()
        admin_phone = os.getenv("BOOTSTRAP_ADMIN_PHONE", "").strip()
        admin_password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "").strip()
        reg_no = os.getenv("BOOTSTRAP_PHARMACIST_REG_NO", "KA-PHARM-2026-0001").strip()

        if admin_email and admin_phone and admin_password:
            existing = (
                await db.execute(select(User).where(User.email == admin_email))
            ).scalar_one_or_none()
            if existing is None:
                admin_user = User(
                    email=admin_email,
                    phone=admin_phone,
                    full_name="MediBridge Lead Pharmacist",
                    password_hash=hash_password(admin_password),
                    is_active=True,
                    is_verified=True,
                )
                await repo.create_user(admin_user)
                await repo.assign_role(
                    user_id=admin_user.id,
                    role_id=roles_by_code[RoleCode.ADMIN_PHARMACIST.value].id,
                )
                await repo.create_pharmacist_profile(
                    PharmacistProfile(
                        user_id=admin_user.id,
                        registration_number=reg_no,
                        licensing_authority="State Pharmacy Council",
                        qualification="B.Pharm / Registered Pharmacist",
                        is_authorized_reviewer=True,
                        verified_at=utc_now(),
                    )
                )
                print(f"Bootstrapped ADMIN_PHARMACIST account: {admin_email}")
            else:
                print(f"ADMIN_PHARMACIST account already exists: {admin_email}")
        else:
            print(
                "Roles seeded. Skipped Admin/Pharmacist creation because "
                "BOOTSTRAP_ADMIN_EMAIL / BOOTSTRAP_ADMIN_PHONE / BOOTSTRAP_ADMIN_PASSWORD are not all set."
            )
        await db.commit()


if __name__ == "__main__":
    asyncio.run(seed())
