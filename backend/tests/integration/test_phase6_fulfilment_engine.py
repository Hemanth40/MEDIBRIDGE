"""Integration tests for Phase 6 multi-source fulfilment engine, mixed packages, fallback, and parent sync."""

from datetime import timedelta
import uuid

from httpx import AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import utc_now
from app.modules.fulfilment.models import Fulfilment
from app.modules.fulfilment.service import FulfilmentService
from app.modules.fulfilment.state_machine import FulfilmentStatus


async def _login_admin(client: AsyncClient, creds: dict[str, str]) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"identifier": creds["email"], "password": creds["password"]},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def _register_verified_partner(
    client: AsyncClient,
    admin_hdr: dict[str, str],
    *,
    email: str,
    phone: str,
    name: str,
    dl: str,
    lat: str,
    lng: str,
) -> tuple[dict[str, str], str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "phone": phone,
            "full_name": f"{name} Owner",
            "password": "PartnerPass123",
            "role": "PARTNER_PHARMACY",
            "partner_details": {
                "pharmacy_name": name,
                "legal_entity_name": f"{name} Pvt Ltd",
                "drug_license_number": dl,
                "address_line1": "10 Main Rd",
                "city": "Bengaluru",
                "state": "Karnataka",
                "postal_code": "560001",
                "latitude": lat,
                "longitude": lng,
            },
        },
    )
    assert reg.status_code == 201, reg.text
    hdr = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    profile = (await client.get("/api/v1/partner/profile", headers=hdr)).json()
    ver = await client.post(
        f"/api/v1/admin/partners/{profile['id']}/verify",
        headers=admin_hdr,
        json={"decision": "APPROVED"},
    )
    assert ver.status_code == 200
    return hdr, profile["id"]


async def _create_customer_and_address(
    client: AsyncClient, *, email: str, phone: str
) -> tuple[dict[str, str], str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "phone": phone,
            "full_name": "Fulfilment Buyer",
            "password": "StrongPass123",
            "role": "CUSTOMER",
        },
    )
    assert reg.status_code == 201, reg.text
    hdr = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    addr = await client.post(
        "/api/v1/customers/me/addresses",
        headers=hdr,
        json={
            "label": "Home",
            "recipient_name": "Fulfilment Buyer",
            "recipient_phone": phone,
            "address_line1": "45 Indiranagar 100ft Rd",
            "city": "Bengaluru",
            "state": "Karnataka",
            "postal_code": "560038",
            "latitude": "12.978000",
            "longitude": "77.640000",
        },
    )
    assert addr.status_code == 201, addr.text
    return hdr, addr.json()["id"]


async def test_hub_only_and_mixed_source_split_and_parent_completion_sync(
    db_session_factory: async_sessionmaker[AsyncSession],
    client: AsyncClient,
    seeded_admin_credentials: dict[str, str],
) -> None:
    admin_hdr = await _login_admin(client, seeded_admin_credentials)
    p1_hdr, p1_id = await _register_verified_partner(
        client,
        admin_hdr,
        email="mix_p1@medibridge.app",
        phone="+919866660001",
        name="Sri Ganesh Medicals",
        dl="DL-MIX-101",
        lat="12.975600",
        lng="77.606600",
    )

    cat = (
        await client.post(
            "/api/v1/admin/categories",
            headers=admin_hdr,
            json={"name": "General", "slug": "general-mix"},
        )
    ).json()

    async def make_med(sku: str, brand: str, price: str) -> dict:
        r = await client.post(
            "/api/v1/admin/medicines",
            headers=admin_hdr,
            json={
                "category_id": cat["id"],
                "sku": sku,
                "brand_name": brand,
                "generic_name": brand,
                "strength": "500 mg",
                "dosage_form": "TABLET",
                "pack_size": "Strip of 10",
                "manufacturer": "Cipla",
                "mrp": price,
                "selling_price": price,
                "rx_required": False,
                "schedule_class": "OTC",
            },
        )
        assert r.status_code == 201, r.text
        return r.json()

    med_para = await make_med("PARA-500", "Paracetamol 500", "30.00")
    med_cet = await make_med("CET-10", "Cetirizine 10", "56.00")
    med_c = await make_med("MED-C", "Medicine C", "80.00")

    future_exp = (utc_now().date() + timedelta(days=200)).isoformat()
    # Stock Paracetamol & Medicine C in Hub ONLY; Cetirizine in Partner ONLY
    for m_id, b_no, qty in [(med_para["id"], "HUB-P1", 20), (med_c["id"], "HUB-C1", 15)]:
        si = await client.post(
            "/api/v1/admin/inventory/hub/stock-in",
            headers=admin_hdr,
            json={
                "medicine_id": m_id,
                "batch_number": b_no,
                "expiry_date": future_exp,
                "quantity": qty,
                "unit_cost": "15.00",
                "reorder_threshold": 5,
            },
        )
        assert si.status_code == 201, si.text

    pi = await client.post(
        "/api/v1/partner/inventory",
        headers=p1_hdr,
        json={
            "medicine_id": med_cet["id"],
            "batch_number": "P1-CET",
            "expiry_date": future_exp,
            "quantity": 10,
            "partner_price": "54.00",
        },
    )
    assert pi.status_code == 201

    cust_hdr, addr_id = await _create_customer_and_address(
        client, email="mix_buyer@medibridge.app", phone="+919866660002"
    )

    # Scenario 1: Hub-only order
    await client.post(
        "/api/v1/cart/items",
        headers=cust_hdr,
        json={"medicine_id": med_para["id"], "quantity": 2},
    )
    hub_order = (
        await client.post(
            "/api/v1/orders/checkout",
            headers=cust_hdr,
            json={"delivery_address_id": addr_id, "payment_method": "COD"},
        )
    ).json()
    await client.post(
        f"/api/v1/admin/orders/{hub_order['id']}/review",
        headers=admin_hdr,
        json={"decision": "APPROVED"},
    )
    hub_alloc = await client.post(
        f"/api/v1/admin/orders/{hub_order['id']}/allocate",
        headers=admin_hdr,
        json={},
    )
    assert hub_alloc.status_code == 200, hub_alloc.text
    hub_res = hub_alloc.json()
    assert hub_res["allocated"] is True
    assert hub_res["order_status"] == "PROCESSING"
    assert len(hub_res["packages"]) == 1
    assert hub_res["packages"][0]["source_type"] == "HUB"
    assert hub_res["packages"][0]["status"] == "STOCK_RESERVED"

    # Verify Hub Paracetamol reserved = 2 (18 left)
    hub_inv = (
        await client.get(
            f"/api/v1/admin/inventory/hub?medicine_id={med_para['id']}",
            headers=admin_hdr,
        )
    ).json()[0]
    assert hub_inv["reserved_quantity"] == 2
    assert hub_inv["available_quantity"] == 18

    # Scenario 3: Mixed-source order (Paracetamol + Cetirizine + Medicine C)
    for m_id in [med_para["id"], med_cet["id"], med_c["id"]]:
        await client.post(
            "/api/v1/cart/items",
            headers=cust_hdr,
            json={"medicine_id": m_id, "quantity": 1},
        )
    mixed_order = (
        await client.post(
            "/api/v1/orders/checkout",
            headers=cust_hdr,
            json={"delivery_address_id": addr_id, "payment_method": "COD"},
        )
    ).json()
    await client.post(
        f"/api/v1/admin/orders/{mixed_order['id']}/review",
        headers=admin_hdr,
        json={"decision": "APPROVED"},
    )

    plan_resp = await client.get(
        f"/api/v1/admin/orders/{mixed_order['id']}/allocation-plan",
        headers=admin_hdr,
    )
    assert plan_resp.status_code == 200
    assert plan_resp.json()["can_auto_allocate"] is True

    mixed_alloc = await client.post(
        f"/api/v1/admin/orders/{mixed_order['id']}/allocate",
        headers=admin_hdr,
        json={},
    )
    assert mixed_alloc.status_code == 200, mixed_alloc.text
    m_res = mixed_alloc.json()
    assert m_res["allocated"] is True
    assert len(m_res["packages"]) == 2
    assert len(m_res["procurement_requests_created"]) == 1

    pkg_hub = next(p for p in m_res["packages"] if p["source_type"] == "HUB")
    pkg_partner = next(p for p in m_res["packages"] if p["source_type"] == "PARTNER")
    assert pkg_hub["status"] == "STOCK_RESERVED"
    assert len(pkg_hub["items"]) == 2  # Paracetamol + Medicine C
    assert pkg_partner["status"] == "AWAITING_PARTNER_CONFIRMATION"
    assert pkg_partner["partner_pharmacy_id"] == p1_id
    assert len(pkg_partner["items"]) == 1  # Cetirizine direct from Partner A

    # Duplicate allocate blocked (409)
    dup = await client.post(
        f"/api/v1/admin/orders/{mixed_order['id']}/allocate",
        headers=admin_hdr,
        json={},
    )
    assert dup.status_code == 409

    # Customer sees both separate packages cleanly
    cust_pkgs = await client.get(
        f"/api/v1/orders/{mixed_order['id']}/fulfilments",
        headers=cust_hdr,
    )
    assert cust_pkgs.status_code == 200
    assert len(cust_pkgs.json()) == 2

    # Partner accepts sourcing request -> Partner stock reserved now!
    p1_reqs = (await client.get("/api/v1/partner/requests", headers=p1_hdr)).json()
    assert len(p1_reqs) == 1
    pr_item_id = p1_reqs[0]["items"][0]["id"]
    acc = await client.post(
        f"/api/v1/partner/requests/{p1_reqs[0]['id']}/accept",
        headers=p1_hdr,
        json={
            "items": [
                {
                    "procurement_item_id": pr_item_id,
                    "confirmed_qty": 1,
                    "confirmed_unit_price": "54.00",
                }
            ]
        },
    )
    assert acc.status_code == 200
    p1_inv = (await client.get("/api/v1/partner/inventory", headers=p1_hdr)).json()[0]
    assert p1_inv["reserved_quantity"] == 1
    assert p1_inv["available_quantity"] == 9

    # Admin advances Hub package -> PREPARING -> READY_FOR_PICKUP
    adv = await client.post(
        f"/api/v1/admin/fulfilments/{pkg_hub['id']}/hub-advance",
        headers=admin_hdr,
        json={"target_status": "READY_FOR_PICKUP"},
    )
    assert adv.status_code == 200
    assert adv.json()["status"] == "READY_FOR_PICKUP"

    # Simulate Package 1 (HUB) DELIVERED while Package 2 (PARTNER) is still STOCK_RESERVED
    async with db_session_factory() as db:
        await db.execute(
            update(Fulfilment)
            .where(Fulfilment.id == uuid.UUID(pkg_hub["id"]))
            .values(status=FulfilmentStatus.DELIVERED.value)
        )
        await db.flush()
        new_status = await FulfilmentService(db).sync_order_status_from_fulfilments_in_tx(
            uuid.UUID(mixed_order["id"])
        )
        await db.commit()
        assert new_status == "PARTIALLY_FULFILLED"

    # Parent must NOT be COMPLETED until Package 2 is also DELIVERED
    o_mid = (await client.get(f"/api/v1/orders/{mixed_order['id']}", headers=cust_hdr)).json()
    assert o_mid["status"] == "PARTIALLY_FULFILLED"

    # Now deliver Package 2 -> parent transitions to COMPLETED
    async with db_session_factory() as db:
        await db.execute(
            update(Fulfilment)
            .where(Fulfilment.id == uuid.UUID(pkg_partner["id"]))
            .values(status=FulfilmentStatus.DELIVERED.value)
        )
        await db.flush()
        final_status = await FulfilmentService(db).sync_order_status_from_fulfilments_in_tx(
            uuid.UUID(mixed_order["id"])
        )
        await db.commit()
        assert final_status == "COMPLETED"

    o_end = (await client.get(f"/api/v1/orders/{mixed_order['id']}", headers=cust_hdr)).json()
    assert o_end["status"] == "COMPLETED"


async def test_partner_rejection_reassignment_intervention_and_cancel_cleanup(
    client: AsyncClient,
    seeded_admin_credentials: dict[str, str],
) -> None:
    admin_hdr = await _login_admin(client, seeded_admin_credentials)
    p1_hdr, p1_id = await _register_verified_partner(
        client,
        admin_hdr,
        email="fb_p1@medibridge.app",
        phone="+919877770001",
        name="Nearest Pharmacy",
        dl="DL-FB-01",
        lat="12.978100",
        lng="77.640100",
    )
    p2_hdr, p2_id = await _register_verified_partner(
        client,
        admin_hdr,
        email="fb_p2@medibridge.app",
        phone="+919877770002",
        name="Backup Pharmacy",
        dl="DL-FB-02",
        lat="12.935200",
        lng="77.624500",
    )

    cat = (
        await client.post(
            "/api/v1/admin/categories",
            headers=admin_hdr,
            json={"name": "Resp", "slug": "resp-fb"},
        )
    ).json()

    med_cet = (
        await client.post(
            "/api/v1/admin/medicines",
            headers=admin_hdr,
            json={
                "category_id": cat["id"],
                "sku": "FB-CET",
                "brand_name": "Cetirizine FB",
                "generic_name": "Cetirizine",
                "strength": "10 mg",
                "dosage_form": "TABLET",
                "pack_size": "Strip of 10",
                "manufacturer": "Cipla",
                "mrp": "60.00",
                "selling_price": "56.00",
                "rx_required": False,
                "schedule_class": "OTC",
            },
        )
    ).json()
    med_rare = (
        await client.post(
            "/api/v1/admin/medicines",
            headers=admin_hdr,
            json={
                "category_id": cat["id"],
                "sku": "FB-RARE",
                "brand_name": "Rare Orphamed",
                "generic_name": "Orphamed",
                "strength": "100 mg",
                "dosage_form": "CAPSULE",
                "pack_size": "Bottle of 10",
                "manufacturer": "Sun",
                "mrp": "500.00",
                "selling_price": "450.00",
                "rx_required": False,
                "schedule_class": "OTC",
            },
        )
    ).json()

    future_exp = (utc_now().date() + timedelta(days=200)).isoformat()
    for hdr, p_price in [(p1_hdr, "54.00"), (p2_hdr, "55.00")]:
        await client.post(
            "/api/v1/partner/inventory",
            headers=hdr,
            json={
                "medicine_id": med_cet["id"],
                "batch_number": f"B-{p_price}",
                "expiry_date": future_exp,
                "quantity": 10,
                "partner_price": p_price,
            },
        )

    cust_hdr, addr_id = await _create_customer_and_address(
        client, email="fb_buyer@medibridge.app", phone="+919877770003"
    )

    # 1. Missing stock order flags Admin Intervention and never silently drops items!
    await client.post(
        "/api/v1/cart/items",
        headers=cust_hdr,
        json={"medicine_id": med_cet["id"], "quantity": 1},
    )
    await client.post(
        "/api/v1/cart/items",
        headers=cust_hdr,
        json={"medicine_id": med_rare["id"], "quantity": 1},
    )
    o_short = (
        await client.post(
            "/api/v1/orders/checkout",
            headers=cust_hdr,
            json={"delivery_address_id": addr_id, "payment_method": "COD"},
        )
    ).json()
    await client.post(
        f"/api/v1/admin/orders/{o_short['id']}/review",
        headers=admin_hdr,
        json={"decision": "APPROVED"},
    )
    short_alloc = await client.post(
        f"/api/v1/admin/orders/{o_short['id']}/allocate",
        headers=admin_hdr,
        json={},
    )
    assert short_alloc.status_code == 200
    assert short_alloc.json()["allocated"] is False
    assert short_alloc.json()["needs_intervention"] is True
    assert "Rare Orphamed" in short_alloc.json()["intervention_reason"]
    # Zero partial packages or stock reserved, and both items still intact
    o_check = (await client.get(f"/api/v1/orders/{o_short['id']}", headers=admin_hdr)).json()
    assert o_check["needs_intervention"] is True
    assert len(o_check["items"]) == 2
    assert len(o_check["fulfilments"]) == 0

    # 2. Partner 1 gets routed Cetirizine (closest), rejects -> 0 reserved -> Admin reassigns Partner 2 -> Cancel cleanup
    await client.post(
        "/api/v1/cart/items",
        headers=cust_hdr,
        json={"medicine_id": med_cet["id"], "quantity": 3},
    )
    o_p = (
        await client.post(
            "/api/v1/orders/checkout",
            headers=cust_hdr,
            json={"delivery_address_id": addr_id, "payment_method": "COD"},
        )
    ).json()
    await client.post(
        f"/api/v1/admin/orders/{o_p['id']}/review",
        headers=admin_hdr,
        json={"decision": "APPROVED"},
    )
    alloc_p = (
        await client.post(
            f"/api/v1/admin/orders/{o_p['id']}/allocate",
            headers=admin_hdr,
            json={},
        )
    ).json()
    assert alloc_p["allocated"] is True
    pkg = alloc_p["packages"][0]
    assert pkg["partner_pharmacy_id"] == p1_id

    # Partner 1 rejects
    p1_reqs = (await client.get("/api/v1/partner/requests", headers=p1_hdr)).json()
    rej = await client.post(
        f"/api/v1/partner/requests/{p1_reqs[0]['id']}/reject",
        headers=p1_hdr,
        json={"reason": "Out of strip today"},
    )
    assert rej.status_code == 200
    assert (await client.get("/api/v1/partner/inventory", headers=p1_hdr)).json()[0][
        "reserved_quantity"
    ] == 0

    # Order flagged for intervention; Admin inspects candidates (Partner 2 ranked top, Partner 1 marked already_rejected)
    flagged_order = (
        await client.get(f"/api/v1/orders/{o_p['id']}", headers=admin_hdr)
    ).json()
    assert flagged_order["needs_intervention"] is True
    assert flagged_order["fulfilments"][0]["status"] == "STOCK_CHECK"

    cands = (
        await client.get(
            f"/api/v1/admin/fulfilments/{pkg['id']}/candidates",
            headers=admin_hdr,
        )
    ).json()
    assert cands[0]["partner_pharmacy_id"] == p2_id
    p1_cand = next(c for c in cands if c["partner_pharmacy_id"] == p1_id)
    assert p1_cand["already_rejected_for_order"] is True

    # Admin reassigns package to Partner 2
    reassigned = await client.post(
        f"/api/v1/admin/fulfilments/{pkg['id']}/reassign-partner",
        headers=admin_hdr,
        json={"partner_pharmacy_id": p2_id},
    )
    assert reassigned.status_code == 200, reassigned.text
    assert reassigned.json()["partner_pharmacy_id"] == p2_id
    assert reassigned.json()["status"] == "AWAITING_PARTNER_CONFIRMATION"
    assert len(reassigned.json()["procurement_requests"]) == 2  # History preserved!

    # Partner 2 accepts -> 3 reserved
    p2_reqs = (await client.get("/api/v1/partner/requests", headers=p2_hdr)).json()
    p2_active = next(r for r in p2_reqs if r["status"] == "SENT_TO_PARTNER")
    acc2 = await client.post(
        f"/api/v1/partner/requests/{p2_active['id']}/accept",
        headers=p2_hdr,
        json={
            "items": [
                {
                    "procurement_item_id": p2_active["items"][0]["id"],
                    "confirmed_qty": 3,
                    "confirmed_unit_price": "55.00",
                }
            ]
        },
    )
    assert acc2.status_code == 200
    assert (await client.get("/api/v1/partner/inventory", headers=p2_hdr)).json()[0][
        "reserved_quantity"
    ] == 3

    # Now cancelling parent order releases Partner 2 reserved stock AND cancels fulfilment/procurement!
    cancel = await client.post(
        f"/api/v1/orders/{o_p['id']}/cancel",
        headers=cust_hdr,
        json={"reason": "Customer changed mind before dispatch"},
    )
    assert cancel.status_code == 200, cancel.text
    assert cancel.json()["status"] == "CANCELLED"
    assert cancel.json()["fulfilments"][0]["status"] == "CANCELLED"
    assert (await client.get("/api/v1/partner/inventory", headers=p2_hdr)).json()[0][
        "reserved_quantity"
    ] == 0

    # 3. Rx-required order cannot bypass pharmacist approval or allocate early (409)
    med_rx = (
        await client.post(
            "/api/v1/admin/medicines",
            headers=admin_hdr,
            json={
                "category_id": cat["id"],
                "sku": "FB-AMOX",
                "brand_name": "Amoxil 500",
                "generic_name": "Amoxicillin",
                "strength": "500 mg",
                "dosage_form": "CAPSULE",
                "pack_size": "Strip of 10",
                "manufacturer": "GSK",
                "mrp": "120.00",
                "selling_price": "110.00",
                "rx_required": True,
                "schedule_class": "H",
            },
        )
    ).json()
    await client.post(
        "/api/v1/cart/items",
        headers=cust_hdr,
        json={"medicine_id": med_rx["id"], "quantity": 1},
    )
    o_rx = (
        await client.post(
            "/api/v1/orders/checkout",
            headers=cust_hdr,
            json={"delivery_address_id": addr_id, "payment_method": "COD"},
        )
    ).json()
    assert o_rx["status"] == "AWAITING_PHARMACIST"
    early_alloc = await client.post(
        f"/api/v1/admin/orders/{o_rx['id']}/allocate",
        headers=admin_hdr,
        json={},
    )
    assert early_alloc.status_code == 409
