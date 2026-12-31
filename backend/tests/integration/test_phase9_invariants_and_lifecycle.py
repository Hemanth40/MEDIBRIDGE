"""Integration tests for Step 1-2 production invariants: PharmacistProfile, Medicine guards, Rx preview/reuse/qty validation, prorated partial-fulfilment cancel, failed delivery rollback, and procurement expiry."""

from datetime import timedelta
from decimal import Decimal
from pathlib import Path
import uuid

from httpx import AsyncClient
import pymupdf
import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.database import utc_now
from app.modules.deliveries.models import Delivery, ProofOfDelivery
from app.modules.procurement.models import ProcurementRequest


def _make_multipage_pdf(pages_lines: list[list[str]]) -> bytes:
    doc = pymupdf.open()
    for lines in pages_lines:
        page = doc.new_page()
        y = 72
        for line in lines:
            page.insert_text((72, y), line, fontsize=12)
            y += 22
    return doc.tobytes()


async def _login(client: AsyncClient, email: str, password: str) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/login", json={"identifier": email, "password": password}
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def test_pharmacist_profile_crud_notifications_and_medicine_update_guards(
    client: AsyncClient,
    seeded_admin_credentials: dict[str, str],
) -> None:
    admin_hdr = await _login(
        client, seeded_admin_credentials["email"], seeded_admin_credentials["password"]
    )

    # 1. Pharmacist profile GET & PUT
    prof = await client.get("/api/v1/admin/pharmacist-profile", headers=admin_hdr)
    assert prof.status_code == 200, prof.text
    assert prof.json()["is_authorized_reviewer"] is True

    updated = await client.put(
        "/api/v1/admin/pharmacist-profile",
        headers=admin_hdr,
        json={
            "registration_number": "KSPC-99201",
            "licensing_authority": "Karnataka State Pharmacy Council",
            "qualification": "M.Pharm Clinical",
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["registration_number"] == "KSPC-99201"
    assert updated.json()["qualification"] == "M.Pharm Clinical"

    # 2. Partner & Driver signups emit notifications to Admin
    p_reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "inv_partner@medibridge.app",
            "phone": "+919877770001",
            "full_name": "Partner Signup",
            "password": "PartnerPass123",
            "role": "PARTNER_PHARMACY",
            "partner_details": {
                "pharmacy_name": "CarePlus Chemists",
                "legal_entity_name": "CarePlus LLP",
                "drug_license_number": "DL-INV-101",
                "address_line1": "11 MG Rd",
                "city": "Bengaluru",
                "state": "Karnataka",
                "postal_code": "560001",
                "latitude": "12.971600",
                "longitude": "77.594600",
            },
        },
    )
    assert p_reg.status_code == 201

    d_reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "inv_driver@medibridge.app",
            "phone": "+919877770002",
            "full_name": "Rider Signup",
            "password": "RiderPass123",
            "role": "DELIVERY_PARTNER",
            "delivery_details": {
                "vehicle_type": "BIKE",
                "vehicle_registration": "KA01INV99",
                "driving_license_number": "DL-DRV-INV01",
            },
        },
    )
    assert d_reg.status_code == 201

    notifs = (await client.get("/api/v1/notifications", headers=admin_hdr)).json()
    titles = " ".join(n["title"] for n in notifs["items"]).lower()
    assert "partner" in titles
    assert "delivery" in titles

    # 3. MedicineUpdate validation rejects selling_price > mrp and Schedule H + OTC conflict
    cat = (
        await client.post(
            "/api/v1/admin/categories",
            headers=admin_hdr,
            json={"name": "Pain Relief", "slug": "pain-inv"},
        )
    ).json()
    med = (
        await client.post(
            "/api/v1/admin/medicines",
            headers=admin_hdr,
            json={
                "category_id": cat["id"],
                "sku": "INV-MED-1",
                "brand_name": "FlexiTab",
                "generic_name": "Ibuprofen",
                "strength": "400 mg",
                "dosage_form": "TABLET",
                "pack_size": "Strip of 10",
                "manufacturer": "Cipla",
                "mrp": "50.00",
                "selling_price": "45.00",
                "rx_required": False,
                "schedule_class": "OTC",
            },
        )
    ).json()

    bad_price = await client.patch(
        f"/api/v1/admin/medicines/{med['id']}",
        headers=admin_hdr,
        json={"selling_price": "80.00"},
    )
    assert bad_price.status_code in (400, 409, 422)

    bad_sched = await client.patch(
        f"/api/v1/admin/medicines/{med['id']}",
        headers=admin_hdr,
        json={"schedule_class": "H", "rx_required": False},
    )
    assert bad_sched.status_code in (400, 409, 422)


async def test_rx_preview_png_double_replace_and_checkout_reuse_qty_guards(
    client: AsyncClient,
    seeded_admin_credentials: dict[str, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PRIVATE_STORAGE_DIR", str(tmp_path / "priv"))
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()

    admin_hdr = await _login(
        client, seeded_admin_credentials["email"], seeded_admin_credentials["password"]
    )
    cat = (
        await client.post(
            "/api/v1/admin/categories",
            headers=admin_hdr,
            json={"name": "Antibiotics", "slug": "abx-inv"},
        )
    ).json()
    amox = (
        await client.post(
            "/api/v1/admin/medicines",
            headers=admin_hdr,
            json={
                "category_id": cat["id"],
                "sku": "INV-AMOX-500",
                "brand_name": "Amoxil 500",
                "generic_name": "Amoxicillin",
                "strength": "500 mg",
                "dosage_form": "CAPSULE",
                "pack_size": "Strip of 10",
                "manufacturer": "Sun Pharma",
                "mrp": "120.00",
                "selling_price": "110.00",
                "rx_required": True,
                "schedule_class": "H",
                "ingredients": [{"ingredient_name": "Amoxicillin", "strength_value": "500 mg"}],
            },
        )
    ).json()
    azith = (
        await client.post(
            "/api/v1/admin/medicines",
            headers=admin_hdr,
            json={
                "category_id": cat["id"],
                "sku": "INV-AZI-500",
                "brand_name": "Azee 500",
                "generic_name": "Azithromycin",
                "strength": "500 mg",
                "dosage_form": "TABLET",
                "pack_size": "Strip of 5",
                "manufacturer": "Cipla",
                "mrp": "130.00",
                "selling_price": "115.00",
                "rx_required": True,
                "schedule_class": "H",
                "ingredients": [{"ingredient_name": "Azithromycin", "strength_value": "500 mg"}],
            },
        )
    ).json()

    c1 = (
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": "rxguard_c1@medibridge.app",
                "phone": "+919877770011",
                "full_name": "Rx Owner",
                "password": "StrongPass123",
                "role": "CUSTOMER",
            },
        )
    ).json()
    c1_hdr = {"Authorization": f"Bearer {c1['access_token']}"}
    c2 = (
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": "rxguard_c2@medibridge.app",
                "phone": "+919877770012",
                "full_name": "Other User",
                "password": "StrongPass123",
                "role": "CUSTOMER",
            },
        )
    ).json()
    c2_hdr = {"Authorization": f"Bearer {c2['access_token']}"}

    addr = (
        await client.post(
            "/api/v1/customers/me/addresses",
            headers=c1_hdr,
            json={
                "label": "Home",
                "recipient_name": "Rx Owner",
                "recipient_phone": "+919877770011",
                "address_line1": "5 Residency Rd",
                "city": "Bengaluru",
                "state": "Karnataka",
                "postal_code": "560001",
            },
        )
    ).json()

    # Upload 2-page PDF
    pdf2 = _make_multipage_pdf(
        [
            ["Cap Amoxicillin 500 mg OD"],
            ["Continued note: Page 2"],
        ]
    )
    up1 = await client.post(
        "/api/v1/prescriptions/upload",
        headers=c1_hdr,
        files={"file": ("twopage.pdf", pdf2, "application/pdf")},
    )
    assert up1.status_code == 201, up1.text
    rx1 = up1.json()

    # Multi-page PNG preview + access isolation
    prev1 = await client.get(f"/api/v1/prescriptions/{rx1['id']}/preview?page=1", headers=c1_hdr)
    assert prev1.status_code == 200
    assert prev1.headers["content-type"].startswith("image/png")
    assert prev1.headers.get("x-total-pages") == "2"
    assert prev1.content.startswith(b"\x89PNG")

    prev2 = await client.get(f"/api/v1/prescriptions/{rx1['id']}/preview?page=2", headers=c1_hdr)
    assert prev2.status_code == 200
    assert prev2.content.startswith(b"\x89PNG")

    forbidden = await client.get(f"/api/v1/prescriptions/{rx1['id']}/preview?page=1", headers=c2_hdr)
    assert forbidden.status_code == 403

    # Request clarification -> Replace once succeeds -> Double replace blocked (409)
    await client.post(
        f"/api/v1/admin/prescriptions/{rx1['id']}/review",
        headers=admin_hdr,
        json={"decision": "CLARIFICATION_REQUIRED", "remarks": "Need clearer quantity"},
    )
    rep1 = await client.post(
        f"/api/v1/prescriptions/{rx1['id']}/replace",
        headers=c1_hdr,
        files={"file": ("clear1.pdf", _make_multipage_pdf([["Cap Amoxicillin 500 mg"]]), "application/pdf")},
    )
    assert rep1.status_code == 201
    rx2 = rep1.json()

    rep_dup = await client.post(
        f"/api/v1/prescriptions/{rx1['id']}/replace",
        headers=c1_hdr,
        files={"file": ("clear2.pdf", _make_multipage_pdf([["Cap Amoxicillin 500 mg"]]), "application/pdf")},
    )
    assert rep_dup.status_code == 409

    # Reject a fresh Rx -> cannot attach rejected Rx at checkout
    up_rej = (
        await client.post(
            "/api/v1/prescriptions/upload",
            headers=c1_hdr,
            files={"file": ("bad.pdf", _make_multipage_pdf([["Blurred"]]), "application/pdf")},
        )
    ).json()
    await client.post(
        f"/api/v1/admin/prescriptions/{up_rej['id']}/review",
        headers=admin_hdr,
        json={"decision": "REJECTED", "remarks": "Invalid signature"},
    )
    await client.post(
        "/api/v1/cart/items",
        headers=c1_hdr,
        json={"medicine_id": amox["id"], "quantity": 1},
    )
    bad_attach = await client.post(
        "/api/v1/orders/checkout",
        headers=c1_hdr,
        json={
            "delivery_address_id": addr["id"],
            "prescription_id": up_rej["id"],
            "payment_method": "COD",
        },
    )
    assert bad_attach.status_code in (400, 409, 422)

    # Approve rx2 strictly for Amoxicillin qty=1
    amox_line = next(i for i in rx2["items"] if i["matched_medicine_id"] == amox["id"])
    rev_ok = await client.post(
        f"/api/v1/admin/prescriptions/{rx2['id']}/review",
        headers=admin_hdr,
        json={
            "decision": "APPROVED",
            "remarks": "Approved 1 unit Amoxicillin only",
            "item_corrections": [
                {
                    "item_id": amox_line["id"],
                    "pharmacist_medicine_id": amox["id"],
                    "pharmacist_corrected_quantity": 1,
                    "is_confirmed_by_pharmacist": True,
                }
            ],
        },
    )
    assert rev_ok.status_code == 200

    # Cart with Azithromycin (not on rx2) fails against approved rx2!
    cart = (await client.get("/api/v1/cart", headers=c1_hdr)).json()
    await client.delete(f"/api/v1/cart/items/{cart['items'][0]['id']}", headers=c1_hdr)
    await client.post(
        "/api/v1/cart/items",
        headers=c1_hdr,
        json={"medicine_id": azith["id"], "quantity": 1},
    )
    wrong_med = await client.post(
        "/api/v1/orders/checkout",
        headers=c1_hdr,
        json={
            "delivery_address_id": addr["id"],
            "prescription_id": rx2["id"],
            "payment_method": "COD",
        },
    )
    assert wrong_med.status_code in (400, 409, 422)

    # Cart with Amoxicillin qty=2 exceeds approved qty=1!
    cart = (await client.get("/api/v1/cart", headers=c1_hdr)).json()
    await client.delete(f"/api/v1/cart/items/{cart['items'][0]['id']}", headers=c1_hdr)
    await client.post(
        "/api/v1/cart/items",
        headers=c1_hdr,
        json={"medicine_id": amox["id"], "quantity": 2},
    )
    over_qty = await client.post(
        "/api/v1/orders/checkout",
        headers=c1_hdr,
        json={
            "delivery_address_id": addr["id"],
            "prescription_id": rx2["id"],
            "payment_method": "COD",
        },
    )
    assert over_qty.status_code in (400, 409, 422)

    # Reduce cart qty to 1 -> succeeds; second active order reusing rx2 MUST fail!
    cart = (await client.get("/api/v1/cart", headers=c1_hdr)).json()
    await client.patch(
        f"/api/v1/cart/items/{cart['items'][0]['id']}",
        headers=c1_hdr,
        json={"quantity": 1},
    )
    ord1 = await client.post(
        "/api/v1/orders/checkout",
        headers=c1_hdr,
        json={
            "delivery_address_id": addr["id"],
            "prescription_id": rx2["id"],
            "payment_method": "COD",
        },
    )
    assert ord1.status_code == 201, ord1.text

    await client.post(
        "/api/v1/cart/items",
        headers=c1_hdr,
        json={"medicine_id": amox["id"], "quantity": 1},
    )
    ord2_replay = await client.post(
        "/api/v1/orders/checkout",
        headers=c1_hdr,
        json={
            "delivery_address_id": addr["id"],
            "prescription_id": rx2["id"],
            "payment_method": "COD",
        },
    )
    assert ord2_replay.status_code == 409
    get_settings.cache_clear()


async def test_partial_fulfilment_cancel_prorated_refund_delivery_fail_and_procurement_expiry(
    db_session_factory: async_sessionmaker[AsyncSession],
    client: AsyncClient,
    seeded_admin_credentials: dict[str, str],
) -> None:
    admin_hdr = await _login(
        client, seeded_admin_credentials["email"], seeded_admin_credentials["password"]
    )

    # Setup partner, driver, customer, 2 OTC meds (1 hub-stocked, 1 partner-stocked)
    p_reg = (
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": "fail_partner@medibridge.app",
                "phone": "+919877770021",
                "full_name": "Partner FailTest",
                "password": "PartnerPass123",
                "role": "PARTNER_PHARMACY",
                "partner_details": {
                    "pharmacy_name": "DualSource Pharmacy",
                    "legal_entity_name": "DualSource LLP",
                    "drug_license_number": "DL-FAIL-01",
                    "address_line1": "80 Indiranagar",
                    "city": "Bengaluru",
                    "state": "Karnataka",
                    "postal_code": "560038",
                    "latitude": "12.978400",
                    "longitude": "77.640800",
                },
            },
        )
    ).json()
    p_hdr = {"Authorization": f"Bearer {p_reg['access_token']}"}
    p_prof = (await client.get("/api/v1/partner/profile", headers=p_hdr)).json()
    await client.post(
        f"/api/v1/admin/partners/{p_prof['id']}/verify",
        headers=admin_hdr,
        json={"decision": "APPROVED"},
    )

    d_reg = (
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": "fail_driver@medibridge.app",
                "phone": "+919877770022",
                "full_name": "FailRider",
                "password": "RiderPass123",
                "role": "DELIVERY_PARTNER",
                "delivery_details": {
                    "vehicle_type": "SCOOTER",
                    "vehicle_registration": "KA01F101",
                    "driving_license_number": "DL-DRV-F01",
                },
            },
        )
    ).json()
    d_hdr = {"Authorization": f"Bearer {d_reg['access_token']}"}
    d_prof = (await client.get("/api/v1/delivery/profile", headers=d_hdr)).json()
    await client.post(
        f"/api/v1/admin/delivery-partners/{d_prof['id']}/verify",
        headers=admin_hdr,
        json={"decision": "APPROVED"},
    )
    await client.patch(
        "/api/v1/delivery/availability",
        headers=d_hdr,
        json={"availability_status": "ONLINE"},
    )

    cat = (
        await client.post(
            "/api/v1/admin/categories",
            headers=admin_hdr,
            json={"name": "Wellness", "slug": "well-inv"},
        )
    ).json()
    m_hub = (
        await client.post(
            "/api/v1/admin/medicines",
            headers=admin_hdr,
            json={
                "category_id": cat["id"],
                "sku": "FAIL-HUB-1",
                "brand_name": "HubDolo",
                "generic_name": "Paracetamol",
                "strength": "500 mg",
                "dosage_form": "TABLET",
                "pack_size": "10s",
                "manufacturer": "Micro",
                "mrp": "60.00",
                "selling_price": "50.00",
                "rx_required": False,
                "schedule_class": "OTC",
            },
        )
    ).json()
    m_prt = (
        await client.post(
            "/api/v1/admin/medicines",
            headers=admin_hdr,
            json={
                "category_id": cat["id"],
                "sku": "FAIL-PRT-1",
                "brand_name": "PartCetzine",
                "generic_name": "Cetirizine",
                "strength": "10 mg",
                "dosage_form": "TABLET",
                "pack_size": "10s",
                "manufacturer": "Reddy",
                "mrp": "90.00",
                "selling_price": "80.00",
                "rx_required": False,
                "schedule_class": "OTC",
            },
        )
    ).json()

    future_exp = (utc_now().date() + timedelta(days=200)).isoformat()
    await client.post(
        "/api/v1/admin/inventory/hub/stock-in",
        headers=admin_hdr,
        json={
            "medicine_id": m_hub["id"],
            "batch_number": "FAIL-HB1",
            "expiry_date": future_exp,
            "quantity": 10,
            "unit_cost": "20.00",
        },
    )
    await client.post(
        "/api/v1/partner/inventory",
        headers=p_hdr,
        json={
            "medicine_id": m_prt["id"],
            "batch_number": "FAIL-PB1",
            "expiry_date": future_exp,
            "quantity": 10,
            "partner_price": "80.00",
        },
    )

    cust = (
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": "fail_cust@medibridge.app",
                "phone": "+919877770023",
                "full_name": "Prorate Buyer",
                "password": "StrongPass123",
                "role": "CUSTOMER",
            },
        )
    ).json()
    c_hdr = {"Authorization": f"Bearer {cust['access_token']}"}
    addr = (
        await client.post(
            "/api/v1/customers/me/addresses",
            headers=c_hdr,
            json={
                "label": "Home",
                "recipient_name": "Prorate Buyer",
                "recipient_phone": "+919877770023",
                "address_line1": "12 Brigade Rd",
                "city": "Bengaluru",
                "state": "Karnataka",
                "postal_code": "560001",
                "latitude": "12.971800",
                "longitude": "77.606800",
            },
        )
    ).json()

    # Order 1: Partner-only order tests lazy procurement expiry
    await client.post(
        "/api/v1/cart/items",
        headers=c_hdr,
        json={"medicine_id": m_prt["id"], "quantity": 1},
    )
    ord_exp = (
        await client.post(
            "/api/v1/orders/checkout",
            headers=c_hdr,
            json={"delivery_address_id": addr["id"], "payment_method": "COD"},
        )
    ).json()
    await client.post(
        f"/api/v1/admin/orders/{ord_exp['id']}/review",
        headers=admin_hdr,
        json={"decision": "APPROVED"},
    )
    await client.post(
        f"/api/v1/admin/orders/{ord_exp['id']}/allocate",
        headers=admin_hdr,
        json={},
    )
    reqs = (await client.get("/api/v1/partner/requests", headers=p_hdr)).json()
    target_req = next(r for r in reqs if r["order_id"] == ord_exp["id"])

    async with db_session_factory() as db:
        await db.execute(
            update(ProcurementRequest)
            .where(ProcurementRequest.id == uuid.UUID(target_req["id"]))
            .values(expires_at=utc_now() - timedelta(minutes=5))
        )
        await db.commit()

    reqs_after = (await client.get("/api/v1/partner/requests", headers=p_hdr)).json()
    expired_req = next(r for r in reqs_after if r["id"] == target_req["id"])
    assert expired_req["status"] == "EXPIRED"

    late_accept = await client.post(
        f"/api/v1/partner/requests/{target_req['id']}/accept",
        headers=p_hdr,
        json={
            "items": [
                {
                    "procurement_item_id": target_req["items"][0]["id"],
                    "confirmed_qty": 1,
                    "confirmed_unit_price": "80.00",
                }
            ]
        },
    )
    assert late_accept.status_code == 409

    # Order 2: Mixed-source SIMULATED paid order -> Partner fails delivery -> Customer cancels remaining -> prorated refund
    await client.post(
        "/api/v1/cart/items",
        headers=c_hdr,
        json={"medicine_id": m_hub["id"], "quantity": 1},
    )
    await client.post(
        "/api/v1/cart/items",
        headers=c_hdr,
        json={"medicine_id": m_prt["id"], "quantity": 1},
    )
    ord_mix = (
        await client.post(
            "/api/v1/orders/checkout",
            headers=c_hdr,
            json={"delivery_address_id": addr["id"], "payment_method": "SIMULATED"},
        )
    ).json()
    await client.post(
        f"/api/v1/payments/orders/{ord_mix['id']}/simulate-success",
        headers=c_hdr,
        json={"idempotency_key": f"sim-{ord_mix['id']}"},
    )
    await client.post(
        f"/api/v1/admin/orders/{ord_mix['id']}/review",
        headers=admin_hdr,
        json={"decision": "APPROVED"},
    )
    alloc = (
        await client.post(
            f"/api/v1/admin/orders/{ord_mix['id']}/allocate",
            headers=admin_hdr,
            json={},
        )
    ).json()
    assert len(alloc["packages"]) == 2
    hub_pkg = next(p for p in alloc["packages"] if p["source_type"] == "HUB")
    prt_pkg = next(p for p in alloc["packages"] if p["source_type"] == "PARTNER")

    # Delivery failure rollback test on hub_pkg
    await client.post(
        f"/api/v1/admin/fulfilments/{hub_pkg['id']}/hub-advance",
        headers=admin_hdr,
        json={"target_status": "READY_FOR_PICKUP"},
    )
    deliv = (
        await client.post(
            f"/api/v1/admin/deliveries/{hub_pkg['id']}/assign",
            headers=admin_hdr,
            json={"delivery_partner_id": d_prof["id"]},
        )
    ).json()
    await client.post(
        f"/api/v1/delivery/assignments/{deliv['active_assignment_id']}/accept",
        headers=d_hdr,
    )
    await client.post(f"/api/v1/delivery/deliveries/{deliv['id']}/arrived-pickup", headers=d_hdr)
    await client.post(f"/api/v1/delivery/deliveries/{deliv['id']}/confirm-pickup", headers=d_hdr)
    await client.post(f"/api/v1/delivery/deliveries/{deliv['id']}/start-transit", headers=d_hdr)

    fail_res = await client.post(
        f"/api/v1/delivery/deliveries/{deliv['id']}/fail",
        headers=d_hdr,
        json={"reason": "Customer unreachable after 3 calls", "return_to_source": True},
    )
    assert fail_res.status_code == 200, fail_res.text
    assert fail_res.json()["status"] == "FAILED"
    assert fail_res.json()["fulfilment_status"] == "RETURNED"
    assert any(e["event_type"] == "DELIVERY_FAILED" for e in fail_res.json()["events"])
    ord_after_fail = (await client.get(f"/api/v1/orders/{ord_mix['id']}", headers=admin_hdr)).json()
    assert ord_after_fail["needs_intervention"] is True

    # Order 3: Mixed-source SIMULATED paid order -> Hub package DELIVERED via OTP, Partner still pending -> Cancel triggers PRORATED refund (< total_amount)
    await client.post(
        "/api/v1/cart/items",
        headers=c_hdr,
        json={"medicine_id": m_hub["id"], "quantity": 1},
    )
    await client.post(
        "/api/v1/cart/items",
        headers=c_hdr,
        json={"medicine_id": m_prt["id"], "quantity": 1},
    )
    ord_prorate = (
        await client.post(
            "/api/v1/orders/checkout",
            headers=c_hdr,
            json={"delivery_address_id": addr["id"], "payment_method": "SIMULATED"},
        )
    ).json()
    await client.post(
        f"/api/v1/payments/orders/{ord_prorate['id']}/simulate-success",
        headers=c_hdr,
        json={"idempotency_key": f"sim-{ord_prorate['id']}"},
    )
    await client.post(
        f"/api/v1/admin/orders/{ord_prorate['id']}/review",
        headers=admin_hdr,
        json={"decision": "APPROVED"},
    )
    alloc3 = (
        await client.post(
            f"/api/v1/admin/orders/{ord_prorate['id']}/allocate",
            headers=admin_hdr,
            json={},
        )
    ).json()
    hub_pkg3 = next(p for p in alloc3["packages"] if p["source_type"] == "HUB")
    await client.post(
        f"/api/v1/admin/fulfilments/{hub_pkg3['id']}/hub-advance",
        headers=admin_hdr,
        json={"target_status": "READY_FOR_PICKUP"},
    )
    deliv3 = (
        await client.post(
            f"/api/v1/admin/deliveries/{hub_pkg3['id']}/assign",
            headers=admin_hdr,
            json={"delivery_partner_id": d_prof["id"]},
        )
    ).json()
    await client.post(
        f"/api/v1/delivery/assignments/{deliv3['active_assignment_id']}/accept",
        headers=d_hdr,
    )
    await client.post(f"/api/v1/delivery/deliveries/{deliv3['id']}/arrived-pickup", headers=d_hdr)
    await client.post(f"/api/v1/delivery/deliveries/{deliv3['id']}/confirm-pickup", headers=d_hdr)
    await client.post(f"/api/v1/delivery/deliveries/{deliv3['id']}/start-transit", headers=d_hdr)
    await client.post(f"/api/v1/delivery/deliveries/{deliv3['id']}/arrived-customer", headers=d_hdr)
    otp_info = (
        await client.get(
            f"/api/v1/orders/{ord_prorate['id']}/packages/{hub_pkg3['id']}/pod-otp",
            headers=c_hdr,
        )
    ).json()
    pod = await client.post(
        f"/api/v1/delivery/deliveries/{deliv3['id']}/verify-pod",
        headers=d_hdr,
        json={"otp": otp_info["otp"], "receiver_name": "Prorate Buyer"},
    )
    assert pod.status_code == 200, pod.text

    cancel_res = await client.post(
        f"/api/v1/orders/{ord_prorate['id']}/cancel",
        headers=c_hdr,
        json={"reason": "Cancel remaining undelivered partner package"},
    )
    assert cancel_res.status_code == 200, cancel_res.text
    billing = (
        await client.get(f"/api/v1/payments/orders/{ord_prorate['id']}", headers=c_hdr)
    ).json()
    assert len(billing["refunds"]) == 1
    assert Decimal("0") < Decimal(billing["refunds"][0]["amount"]) < Decimal(ord_prorate["total_amount"])


async def test_rejected_rx_replacement_locked_otp_persistence_and_failed_delivery_redispatch(
    db_session_factory: async_sessionmaker[AsyncSession],
    client: AsyncClient,
    seeded_admin_credentials: dict[str, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify REJECTED Rx replacement, locked-OTP expiry persistence, failed-delivery re-dispatch & active-transit cancel guard."""
    monkeypatch.setenv("PRIVATE_STORAGE_DIR", str(tmp_path / "priv_hardening"))
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()

    admin_hdr = await _login(
        client, seeded_admin_credentials["email"], seeded_admin_credentials["password"]
    )
    cust = (
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": "harden_cust@medibridge.app",
                "phone": "+919877770091",
                "full_name": "Hardening Buyer",
                "password": "StrongPass123",
                "role": "CUSTOMER",
            },
        )
    ).json()
    c_hdr = {"Authorization": f"Bearer {cust['access_token']}"}
    addr = (
        await client.post(
            "/api/v1/customers/me/addresses",
            headers=c_hdr,
            json={
                "label": "Home",
                "recipient_name": "Hardening Buyer",
                "recipient_phone": "+919877770091",
                "address_line1": "90 Lavelle Rd",
                "city": "Bengaluru",
                "state": "Karnataka",
                "postal_code": "560001",
                "latitude": "12.971800",
                "longitude": "77.596800",
            },
        )
    ).json()

    # 1. Rejected prescription can be replaced cleanly with a fresh upload
    rx_bad = (
        await client.post(
            "/api/v1/prescriptions/upload",
            headers=c_hdr,
            files={
                "file": (
                    "illegible.pdf",
                    _make_multipage_pdf([["Illegible Rx"]]),
                    "application/pdf",
                )
            },
        )
    ).json()
    await client.post(
        f"/api/v1/admin/prescriptions/{rx_bad['id']}/review",
        headers=admin_hdr,
        json={"decision": "REJECTED", "remarks": "Signature missing"},
    )
    rep_res = await client.post(
        f"/api/v1/prescriptions/{rx_bad['id']}/replace",
        headers=c_hdr,
        files={
            "file": (
                "valid.pdf",
                _make_multipage_pdf([["Tab Paracetamol 500 mg OD"]]),
                "application/pdf",
            )
        },
    )
    assert rep_res.status_code == 201, rep_res.text
    assert rep_res.json()["replaced_from_prescription_id"] == rx_bad["id"]

    # 2. Setup 2 approved ONLINE drivers + Hub medicine + Order
    drivers: list[tuple[dict[str, str], str]] = []
    for idx in (1, 2):
        d_reg = (
            await client.post(
                "/api/v1/auth/register",
                json={
                    "email": f"harden_drv_{idx}@medibridge.app",
                    "phone": f"+91987777009{idx + 1}",
                    "full_name": f"Driver {idx}",
                    "password": "RiderPass123",
                    "role": "DELIVERY_PARTNER",
                    "delivery_details": {
                        "vehicle_type": "BIKE",
                        "vehicle_registration": f"KA01H90{idx}",
                        "driving_license_number": f"DL-HARDEN-{idx}",
                    },
                },
            )
        ).json()
        dh = {"Authorization": f"Bearer {d_reg['access_token']}"}
        dp = (await client.get("/api/v1/delivery/profile", headers=dh)).json()
        await client.post(
            f"/api/v1/admin/delivery-partners/{dp['id']}/verify",
            headers=admin_hdr,
            json={"decision": "APPROVED"},
        )
        await client.patch(
            "/api/v1/delivery/availability",
            headers=dh,
            json={"availability_status": "ONLINE"},
        )
        drivers.append((dh, dp["id"]))

    cat = (
        await client.post(
            "/api/v1/admin/categories",
            headers=admin_hdr,
            json={"name": "Pain", "slug": "pain-harden"},
        )
    ).json()
    med = (
        await client.post(
            "/api/v1/admin/medicines",
            headers=admin_hdr,
            json={
                "category_id": cat["id"],
                "sku": "HRD-PCM-500",
                "brand_name": "Calpol 500",
                "generic_name": "Paracetamol",
                "strength": "500 mg",
                "dosage_form": "TABLET",
                "pack_size": "10s",
                "manufacturer": "GSK",
                "mrp": "40.00",
                "selling_price": "35.00",
                "rx_required": False,
                "schedule_class": "OTC",
            },
        )
    ).json()
    await client.post(
        "/api/v1/admin/inventory/hub/stock-in",
        headers=admin_hdr,
        json={
            "medicine_id": med["id"],
            "batch_number": "HRD-B1",
            "expiry_date": (utc_now().date() + timedelta(days=180)).isoformat(),
            "quantity": 10,
            "unit_cost": "15.00",
        },
    )
    await client.post(
        "/api/v1/cart/items",
        headers=c_hdr,
        json={"medicine_id": med["id"], "quantity": 1},
    )
    order = (
        await client.post(
            "/api/v1/orders/checkout",
            headers=c_hdr,
            json={"delivery_address_id": addr["id"], "payment_method": "COD"},
        )
    ).json()
    await client.post(
        f"/api/v1/admin/orders/{order['id']}/review",
        headers=admin_hdr,
        json={"decision": "APPROVED"},
    )
    alloc = (
        await client.post(
            f"/api/v1/admin/orders/{order['id']}/allocate",
            headers=admin_hdr,
            json={},
        )
    ).json()
    pkg_id = alloc["packages"][0]["id"]
    await client.post(
        f"/api/v1/admin/fulfilments/{pkg_id}/hub-advance",
        headers=admin_hdr,
        json={"target_status": "READY_FOR_PICKUP"},
    )

    d1_hdr, d1_id = drivers[0]
    d2_hdr, d2_id = drivers[1]
    deliv = (
        await client.post(
            f"/api/v1/admin/deliveries/{pkg_id}/assign",
            headers=admin_hdr,
            json={"delivery_partner_id": d1_id},
        )
    ).json()
    await client.post(
        f"/api/v1/delivery/assignments/{deliv['active_assignment_id']}/accept",
        headers=d1_hdr,
    )
    await client.post(f"/api/v1/delivery/deliveries/{deliv['id']}/arrived-pickup", headers=d1_hdr)
    await client.post(f"/api/v1/delivery/deliveries/{deliv['id']}/confirm-pickup", headers=d1_hdr)

    # 3. Cannot cancel parent order while package is PICKED_UP / in transit (409)
    cancel_in_transit = await client.post(
        f"/api/v1/orders/{order['id']}/cancel",
        headers=c_hdr,
        json={"reason": "Too late cancel"},
    )
    assert cancel_in_transit.status_code == 409

    await client.post(f"/api/v1/delivery/deliveries/{deliv['id']}/start-transit", headers=d1_hdr)
    await client.post(f"/api/v1/delivery/deliveries/{deliv['id']}/arrived-customer", headers=d1_hdr)

    # 4. Trigger POD lockout via 5 bad attempts -> expiring otp_expires_at while locked MUST keep 429 POD_LOCKED!
    for _ in range(5):
        bad = await client.post(
            f"/api/v1/delivery/deliveries/{deliv['id']}/verify-pod",
            headers=d1_hdr,
            json={"otp": "000000"},
        )
        assert bad.status_code in (422, 429)

    async with db_session_factory() as db:
        await db.execute(
            update(ProofOfDelivery)
            .where(ProofOfDelivery.delivery_id == uuid.UUID(deliv["id"]))
            .values(otp_expires_at=utc_now() - timedelta(minutes=2))
        )
        await db.commit()

    locked_check = await client.get(
        f"/api/v1/orders/{order['id']}/packages/{pkg_id}/pod-otp",
        headers=c_hdr,
    )
    assert locked_check.status_code == 429

    # 5. Driver 1 fails delivery -> Admin re-assigns Driver 2 cleanly!
    fail_res = await client.post(
        f"/api/v1/delivery/deliveries/{deliv['id']}/fail",
        headers=d1_hdr,
        json={"reason": "Door locked", "return_to_source": True},
    )
    assert fail_res.status_code == 200
    assert fail_res.json()["status"] == "FAILED"

    reassigned = await client.post(
        f"/api/v1/admin/deliveries/{pkg_id}/assign",
        headers=admin_hdr,
        json={"delivery_partner_id": d2_id},
    )
    assert reassigned.status_code == 201, reassigned.text
    assert reassigned.json()["status"] == "ASSIGNED"
    assert reassigned.json()["delivery_partner_id"] == d2_id
    assert reassigned.json()["fulfilment_status"] == "READY_FOR_PICKUP"
    assert reassigned.json()["pod_attempts_used"] == 0
    assert reassigned.json()["pod_locked_until"] is None

    ord_reassigned = (
        await client.get(f"/api/v1/orders/{order['id']}", headers=admin_hdr)
    ).json()
    assert ord_reassigned["needs_intervention"] is False

    # Driver 2 completes delivery end-to-end with fresh OTP
    acc2 = await client.post(
        f"/api/v1/delivery/assignments/{reassigned.json()['active_assignment_id']}/accept",
        headers=d2_hdr,
    )
    assert acc2.status_code == 200
    assert (await client.post(f"/api/v1/delivery/deliveries/{deliv['id']}/arrived-pickup", headers=d2_hdr)).status_code == 200
    assert (await client.post(f"/api/v1/delivery/deliveries/{deliv['id']}/confirm-pickup", headers=d2_hdr)).status_code == 200
    assert (await client.post(f"/api/v1/delivery/deliveries/{deliv['id']}/start-transit", headers=d2_hdr)).status_code == 200
    assert (await client.post(f"/api/v1/delivery/deliveries/{deliv['id']}/arrived-customer", headers=d2_hdr)).status_code == 200
    fresh_otp = await client.get(
        f"/api/v1/orders/{order['id']}/packages/{pkg_id}/pod-otp",
        headers=c_hdr,
    )
    assert fresh_otp.status_code == 200
    verified = await client.post(
        f"/api/v1/delivery/deliveries/{deliv['id']}/verify-pod",
        headers=d2_hdr,
        json={"otp": fresh_otp.json()["otp"], "receiver_name": "Hardening Buyer"},
    )
    assert verified.status_code == 200, verified.text
    assert verified.json()["status"] == "DELIVERED"
    get_settings.cache_clear()
