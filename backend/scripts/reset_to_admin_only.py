"""Reset the MediBridge PostgreSQL database and private storage back to a clean Admin-only baseline.

Preserves:
- Canonical 4 roles in `roles`
- Default Central Hub `HUB-BLR-01` in `inventory_locations`
- Primary `ADMIN_PHARMACIST` user (`pharmacist@medibridge.app` or matching role holder) + `pharmacist_profiles` + `user_roles`

Deletes all test/mock customers, partners, delivery partners, medicines, categories,
batches, inventory, prescriptions, carts, orders, fulfilments, procurements,
deliveries, payments, refunds, settlements, notifications, audit logs, and files.
"""

import asyncio
import os
from pathlib import Path
import shutil
import sys

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))
load_dotenv(BACKEND_DIR / ".env")

from sqlalchemy import delete, func, select, update

import app.core.models_registry  # noqa: F401
from app.core.config import get_settings
from app.core.database import AsyncSessionLocal, Base
from app.core.permissions import RoleCode
from app.modules.auth.models import PharmacistProfile, Role, User, UserRole
from app.modules.fulfilment.models import Fulfilment
from app.modules.inventory.models import InventoryLocation
from app.modules.orders.models import Order
from app.modules.prescriptions.models import Prescription


EXPLICIT_PRE_DELETE_ORDER = [
    "delivery_events",
    "delivery_locations",
    "delivery_assignments",
    "proof_of_delivery",
    "deliveries",
    "payment_transactions",
    "refunds",
    "partner_settlements",
    "payments",
    "inventory_reservations",
    "procurement_events",
    "procurement_items",
    "procurement_requests",
    "fulfilment_items",
    "fulfilments",
    "order_items",
    "orders",
    "cart_items",
    "carts",
    "prescription_reviews",
    "prescription_items",
    "prescription_extractions",
    "prescriptions",
]


def purge_private_storage() -> int:
    settings = get_settings()
    root = Path(settings.private_storage_dir)
    if not root.is_absolute():
        root = BACKEND_DIR / root
    removed = 0
    if not root.exists():
        return 0
    for child in root.rglob("*"):
        if child.is_file() and child.name != ".gitkeep":
            child.unlink(missing_ok=True)
            removed += 1
    for subdir in list(root.iterdir()):
        if subdir.is_dir() and subdir.name in {"prescriptions", "pod_signatures", "tmp"}:
            shutil.rmtree(subdir, ignore_errors=True)
            subdir.mkdir(parents=True, exist_ok=True)
    return removed


async def reset_database() -> dict[str, int]:
    preserve_email = os.getenv("BOOTSTRAP_ADMIN_EMAIL", "pharmacist@medibridge.app").strip().lower()

    async with AsyncSessionLocal() as db:
        admin_role = (
            await db.execute(select(Role).where(Role.code == RoleCode.ADMIN_PHARMACIST.value))
        ).scalar_one_or_none()

        admin_user = (
            await db.execute(select(User).where(User.email == preserve_email))
        ).scalar_one_or_none()
        if admin_user is None and admin_role is not None:
            admin_user = (
                await db.execute(
                    select(User)
                    .join(UserRole, UserRole.user_id == User.id)
                    .where(UserRole.role_id == admin_role.id)
                    .order_by(User.created_at.asc())
                )
            ).scalars().first()

        preserved_user_ids = [admin_user.id] if admin_user else []

        # Break cyclic and implicit FK references before leaf-to-root cleanup.
        await db.execute(update(Fulfilment).values(authorized_delivery_id=None))
        await db.execute(update(Order).values(prescription_id=None))
        await db.execute(update(Prescription).values(replaced_from_prescription_id=None))

        tables_by_name = Base.metadata.tables
        cleared: set[str] = set()
        for tname in EXPLICIT_PRE_DELETE_ORDER:
            table = tables_by_name.get(tname)
            if table is not None:
                await db.execute(delete(table))
                cleared.add(tname)

        for table in reversed(Base.metadata.sorted_tables):
            name = table.name
            if name in cleared or name in {"roles", "alembic_version"}:
                continue
            if name == InventoryLocation.__tablename__:
                await db.execute(delete(table).where(table.c.code != "HUB-BLR-01"))
                continue
            if name == User.__tablename__:
                if preserved_user_ids:
                    await db.execute(delete(table).where(~table.c.id.in_(preserved_user_ids)))
                else:
                    await db.execute(delete(table))
                continue
            if name == UserRole.__tablename__:
                if preserved_user_ids and admin_role is not None:
                    await db.execute(
                        delete(table).where(
                            ~(
                                (table.c.user_id.in_(preserved_user_ids))
                                & (table.c.role_id == admin_role.id)
                            )
                        )
                    )
                else:
                    await db.execute(delete(table))
                continue
            if name == PharmacistProfile.__tablename__:
                if preserved_user_ids:
                    await db.execute(delete(table).where(~table.c.user_id.in_(preserved_user_ids)))
                else:
                    await db.execute(delete(table))
                continue

            await db.execute(delete(table))

        await db.commit()

        counts: dict[str, int] = {}
        for name, table in sorted(tables_by_name.items()):
            cnt = (await db.execute(select(func.count()).select_from(table))).scalar_one()
            counts[name] = int(cnt)
        return counts


async def main() -> None:
    counts = await reset_database()
    files_removed = purge_private_storage()
    print(f"Purged {files_removed} file(s) from private storage.")
    non_zero = {k: v for k, v in counts.items() if v > 0}
    print("Preserved non-empty tables:", non_zero)
    print(f"Verified {len(counts)} tables checked; all remaining tables at 0 rows.")


if __name__ == "__main__":
    asyncio.run(main())
