"""Integration and PostgreSQL concurrency tests for Phase 4 Hub inventory."""

import asyncio
from datetime import timedelta
from decimal import Decimal
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import Settings, get_settings
from app.core.database import Base, utc_now
from app.modules.auth.models import User
from app.modules.auth.repository import AuthRepository
from app.modules.customers.models import CustomerAddress, CustomerProfile
from app.modules.inventory.models import (
    HubInventory,
    InventoryMovement,
    MedicineBatch,
)
from app.modules.inventory.service import InsufficientStockError, InventoryService
from app.modules.medicines.models import Category, Medicine
from app.modules.orders.models import Order, OrderItem


async def _login_admin(client: AsyncClient, creds: dict[str, str]) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"identifier": creds["email"], "password": creds["password"]},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def _seed_medicine(client: AsyncClient, admin_hdr: dict[str, str]) -> str:
    cat = (
        await client.post(
            "/api/v1/admin/categories",
            headers=admin_hdr,
            json={"name": "Analgesics", "slug": "analgesics"},
        )
    ).json()
    med = (
        await client.post(
            "/api/v1/admin/medicines",
            headers=admin_hdr,
            json={
                "category_id": cat["id"],
                "sku": "HUB-PARA-500",
                "brand_name": "Dolo 500",
                "generic_name": "Paracetamol",
                "strength": "500 mg",
                "dosage_form": "TABLET",
                "pack_size": "Strip of 10 tablets",
                "manufacturer": "Micro Labs",
                "mrp": "30.00",
                "selling_price": "20.00",
                "rx_required": False,
                "schedule_class": "OTC",
            },
        )
    ).json()
    return med["id"]


async def test_stock_in_expiry_rejection_recall_exclusion_and_alerts(
    client: AsyncClient, seeded_admin_credentials: dict[str, str]
) -> None:
    admin_hdr = await _login_admin(client, seeded_admin_credentials)
    med_id = await _seed_medicine(client, admin_hdr)
    today = utc_now().date()

    # Already expired batch cannot be stocked in (422)
    bad_exp = await client.post(
        "/api/v1/admin/inventory/hub/stock-in",
        headers=admin_hdr,
        json={
            "medicine_id": med_id,
            "batch_number": "EXP-OLD-01",
            "expiry_date": (today - timedelta(days=1)).isoformat(),
            "quantity": 50,
            "unit_cost": "12.00",
        },
    )
    assert bad_exp.status_code == 422

    # Valid batch expiring in 15 days (triggers expiring_soon alert + low stock if <= threshold)
    ok1 = await client.post(
        "/api/v1/admin/inventory/hub/stock-in",
        headers=admin_hdr,
        json={
            "medicine_id": med_id,
            "batch_number": "B-SOON-01",
            "expiry_date": (today + timedelta(days=15)).isoformat(),
            "quantity": 10,
            "unit_cost": "12.00",
            "reorder_threshold": 20,
        },
    )
    assert ok1.status_code == 201
    inv1 = ok1.json()
    assert inv1["total_quantity"] == 10
    assert inv1["reserved_quantity"] == 0
    assert inv1["available_quantity"] == 10

    # Customer discovery reflects real Hub stock = 10
    med_pub = (await client.get(f"/api/v1/medicines/{med_id}")).json()
    assert med_pub["hub_available_quantity"] == 10
    assert med_pub["in_stock"] is True

    # Alerts include both low_stock and expiring_soon
    alerts = (await client.get("/api/v1/admin/inventory/alerts?expiring_days=30", headers=admin_hdr)).json()
    assert any(a["medicine_id"] == med_id for a in alerts["low_stock"])
    assert any(a["batch_number"] == "B-SOON-01" for a in alerts["expiring_soon"])

    # Recalling the batch immediately removes it from customer-facing availability
    rec = await client.post(
        f"/api/v1/admin/inventory/batches/{inv1['batch_id']}/recall",
        headers=admin_hdr,
        json={"is_recalled": True, "reason": "Manufacturer recall notice"},
    )
    assert rec.status_code == 200
    med_recalled = (await client.get(f"/api/v1/medicines/{med_id}")).json()
    assert med_recalled["hub_available_quantity"] == 0
    assert med_recalled["in_stock"] is False


async def test_fefo_reservation_adjustment_guard_and_release(
    db_session_factory: async_sessionmaker[AsyncSession],
    client: AsyncClient,
    seeded_admin_credentials: dict[str, str],
) -> None:
    admin_hdr = await _login_admin(client, seeded_admin_credentials)
    med_id = await _seed_medicine(client, admin_hdr)
    today = utc_now().date()

    # Batch A expires in 30 days (qty 4); Batch B expires in 180 days (qty 10)
    b_a = (
        await client.post(
            "/api/v1/admin/inventory/hub/stock-in",
            headers=admin_hdr,
            json={
                "medicine_id": med_id,
                "batch_number": "B-FEFO-A",
                "expiry_date": (today + timedelta(days=30)).isoformat(),
                "quantity": 4,
                "unit_cost": "10.00",
            },
        )
    ).json()
    b_b = (
        await client.post(
            "/api/v1/admin/inventory/hub/stock-in",
            headers=admin_hdr,
            json={
                "medicine_id": med_id,
                "batch_number": "B-FEFO-B",
                "expiry_date": (today + timedelta(days=180)).isoformat(),
                "quantity": 10,
                "unit_cost": "10.00",
            },
        )
    ).json()

    # Create a customer + order row directly to exercise FEFO reservation & release
    reg = (
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": "fefo@medibridge.app",
                "phone": "+919833333301",
                "full_name": "FEFO Tester",
                "password": "StrongPass123",
                "role": "CUSTOMER",
            },
        )
    ).json()
    cust_hdr = {"Authorization": f"Bearer {reg['access_token']}"}
    addr = (
        await client.post(
            "/api/v1/customers/me/addresses",
            headers=cust_hdr,
            json={
                "label": "Home",
                "recipient_name": "FEFO Tester",
                "recipient_phone": "+919833333301",
                "address_line1": "10 Main Rd",
                "city": "Bengaluru",
                "state": "Karnataka",
                "postal_code": "560001",
            },
        )
    ).json()
    await client.post(
        "/api/v1/cart/items",
        headers=cust_hdr,
        json={"medicine_id": med_id, "quantity": 6},
    )
    order = (
        await client.post(
            "/api/v1/orders/checkout",
            headers=cust_hdr,
            json={"delivery_address_id": addr["id"], "payment_method": "COD"},
        )
    ).json()

    order_uuid = uuid.UUID(order["id"])
    order_item_uuid = uuid.UUID(order["items"][0]["id"])
    med_uuid = uuid.UUID(med_id)

    async with db_session_factory() as db:
        reservations = await InventoryService(db).reserve_hub_stock_in_tx(
            medicine_id=med_uuid,
            quantity=6,
            order_id=order_uuid,
            order_item_id=order_item_uuid,
        )
        await db.commit()
        assert len(reservations) == 2
        # Earliest expiry batch (4 units) fully consumed first, then 2 units from Batch B
        by_batch = {str(r.batch_id): r.quantity for r in reservations}
        assert by_batch[b_a["batch_id"]] == 4
        assert by_batch[b_b["batch_id"]] == 2

    # Attempting negative adjustment below reserved_quantity (4) fails cleanly (409)
    bad_adj = await client.post(
        "/api/v1/admin/inventory/hub/adjust",
        headers=admin_hdr,
        json={
            "hub_inventory_id": b_a["id"],
            "movement_type": "ADJUST",
            "quantity_delta": -2,
            "notes": "Damaged unit write-off",
        },
    )
    assert bad_adj.status_code == 409

    # Cancelling the order releases all reservations back to available stock!
    cancel_res = await client.post(
        f"/api/v1/orders/{order['id']}/cancel",
        headers=cust_hdr,
        json={"reason": "No longer needed"},
    )
    assert cancel_res.status_code == 200

    med_after = (await client.get(f"/api/v1/medicines/{med_id}")).json()
    assert med_after["hub_available_quantity"] == 14


async def test_concurrent_checkout_for_final_stock_on_live_postgresql() -> None:
    """Mandatory Scenario 6: two concurrent transactions race for final 1 unit on Neon PostgreSQL."""
    get_settings.cache_clear()
    settings = get_settings()
    if not settings.database_url or "sqlite" in settings.database_url:
        pytest.skip("PostgreSQL DATABASE_URL required for SELECT FOR UPDATE race test")

    cfg = Settings(database_url=settings.database_url)
    url, connect_args = cfg.build_async_engine_config()
    engine = create_async_engine(url, connect_args=connect_args, pool_size=5)
    schema_name = f"pytest_race_{uuid.uuid4().hex[:8]}"

    try:
        async with engine.begin() as conn:
            await conn.execute(text(f"CREATE SCHEMA {schema_name}"))
            await conn.execute(text(f"SET LOCAL search_path TO {schema_name}"))
            await conn.run_sync(Base.metadata.create_all)

        # Bind every session in this race test to the isolated PostgreSQL schema
        session_factory = async_sessionmaker(
            bind=engine, class_=AsyncSession, expire_on_commit=False
        )

        async def _open_scoped_session() -> AsyncSession:
            s = session_factory()
            await s.execute(text(f"SET search_path TO {schema_name}"))
            return s

        # Seed isolated test customer, address, medicine, batch with total_quantity = 1, and 2 orders
        s0 = await _open_scoped_session()
        try:
            await AuthRepository(s0).ensure_roles_seeded()
            u = User(
                email="race@medibridge.app",
                phone="+919844444401",
                full_name="Race User",
                password_hash="x",
                is_active=True,
            )
            s0.add(u)
            await s0.flush()
            cp = CustomerProfile(user_id=u.id)
            s0.add(cp)
            await s0.flush()
            addr = CustomerAddress(
                customer_id=cp.id,
                label="Home",
                recipient_name="Race User",
                recipient_phone="+919844444401",
                address_line1="1 Race Rd",
                city="Bengaluru",
                state="Karnataka",
                postal_code="560001",
                is_default=True,
            )
            s0.add(addr)
            cat = Category(name="RaceCat", slug="racecat")
            s0.add(cat)
            await s0.flush()
            med = Medicine(
                category_id=cat.id,
                sku="RACE-1",
                brand_name="LastUnit 500",
                generic_name="TestDrug",
                strength="500 mg",
                dosage_form="TABLET",
                pack_size="1 strip",
                manufacturer="TestLab",
                mrp=Decimal("50.00"),
                selling_price=Decimal("40.00"),
                rx_required=False,
                schedule_class="OTC",
            )
            s0.add(med)
            await s0.flush()
            hub = await InventoryService(s0).repo.get_or_create_default_hub()
            batch = MedicineBatch(
                medicine_id=med.id,
                batch_number="RACE-B1",
                expiry_date=utc_now().date() + timedelta(days=90),
            )
            s0.add(batch)
            await s0.flush()
            inv = HubInventory(
                location_id=hub.id,
                medicine_id=med.id,
                batch_id=batch.id,
                total_quantity=1,
                reserved_quantity=0,
                unit_cost=Decimal("20.00"),
            )
            s0.add(inv)
            o1 = Order(
                order_number="MB-RACE-1",
                customer_id=cp.id,
                delivery_address_id=addr.id,
                handover_mode="DOORSTEP",
                status="APPROVED",
                payment_method="COD",
                subtotal_amount=Decimal("40.00"),
                total_amount=Decimal("40.00"),
            )
            o2 = Order(
                order_number="MB-RACE-2",
                customer_id=cp.id,
                delivery_address_id=addr.id,
                handover_mode="DOORSTEP",
                status="APPROVED",
                payment_method="COD",
                subtotal_amount=Decimal("40.00"),
                total_amount=Decimal("40.00"),
            )
            s0.add_all([o1, o2])
            await s0.flush()
            oi1 = OrderItem(
                order_id=o1.id,
                medicine_id=med.id,
                medicine_name_snapshot="LastUnit 500",
                strength_snapshot="500 mg",
                dosage_form_snapshot="TABLET",
                rx_required_snapshot=False,
                unit_price=Decimal("40.00"),
                quantity=1,
                line_total=Decimal("40.00"),
            )
            oi2 = OrderItem(
                order_id=o2.id,
                medicine_id=med.id,
                medicine_name_snapshot="LastUnit 500",
                strength_snapshot="500 mg",
                dosage_form_snapshot="TABLET",
                rx_required_snapshot=False,
                unit_price=Decimal("40.00"),
                quantity=1,
                line_total=Decimal("40.00"),
            )
            s0.add_all([oi1, oi2])
            await s0.commit()
            med_id = med.id
            inv_id = inv.id
            o1_id, oi1_id = o1.id, oi1.id
            o2_id, oi2_id = o2.id, oi2.id
        finally:
            await s0.close()

        barrier = asyncio.Barrier(2)

        async def try_reserve(order_id: uuid.UUID, order_item_id: uuid.UUID) -> str:
            s = await _open_scoped_session()
            try:
                await barrier.wait()
                await InventoryService(s).reserve_hub_stock_in_tx(
                    medicine_id=med_id,
                    quantity=1,
                    order_id=order_id,
                    order_item_id=order_item_id,
                )
                await s.commit()
                return "RESERVED"
            except InsufficientStockError:
                await s.rollback()
                return "REJECTED"
            finally:
                await s.close()

        outcomes = await asyncio.gather(
            try_reserve(o1_id, oi1_id),
            try_reserve(o2_id, oi2_id),
        )
        assert sorted(outcomes) == ["REJECTED", "RESERVED"]

        # Verify DB invariant: reserved == 1, total == 1, available == 0
        s_check = await _open_scoped_session()
        try:
            final_inv = (
                await s_check.execute(
                    select(HubInventory).where(HubInventory.id == inv_id)
                )
            ).scalar_one()
            assert final_inv.total_quantity == 1
            assert final_inv.reserved_quantity == 1
            assert final_inv.available_quantity == 0
        finally:
            await s_check.close()
    finally:
        async with engine.begin() as conn:
            await conn.execute(text(f"DROP SCHEMA IF EXISTS {schema_name} CASCADE"))
        await engine.dispose()
