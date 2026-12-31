"""Integration tests for Phase 5 partner inventory, sourcing, rejection, and handover guardrails."""

from datetime import timedelta
import uuid

from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import utc_now
from app.modules.fulfilment.models import Fulfilment


async def _login_admin(client: AsyncClient, creds: dict[str, str]) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"identifier": creds["email"], "password": creds["password"]},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def _register_and_verify_partner(
    client: AsyncClient,
    admin_hdr: dict[str, str],
    *,
    email: str,
    phone: str,
    name: str,
    dl: str,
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
                "address_line1": "10 Market St",
                "city": "Bengaluru",
                "state": "Karnataka",
                "postal_code": "560001",
                "latitude": "12.975600",
                "longitude": "77.606600",
            },
        },
    )
    assert reg.status_code == 201, reg.text
    partner_hdr = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    profile = (await client.get("/api/v1/partner/profile", headers=partner_hdr)).json()

    # Before verification, partner cannot add inventory (403)
    blocked = await client.post(
        "/api/v1/partner/inventory",
        headers=partner_hdr,
        json={
            "medicine_id": str(uuid.uuid4()),
            "batch_number": "B1",
            "expiry_date": (utc_now().date() + timedelta(days=90)).isoformat(),
            "quantity": 10,
            "partner_price": "50.00",
        },
    )
    assert blocked.status_code == 403

    verify = await client.post(
        f"/api/v1/admin/partners/{profile['id']}/verify",
        headers=admin_hdr,
        json={"decision": "APPROVED"},
    )
    assert verify.status_code == 200
    return partner_hdr, profile["id"]


async def test_partner_inventory_sourcing_reject_reserves_zero_and_handover_guard(
    db_session_factory: async_sessionmaker[AsyncSession],
    client: AsyncClient,
    seeded_admin_credentials: dict[str, str],
) -> None:
    admin_hdr = await _login_admin(client, seeded_admin_credentials)
    p1_hdr, p1_id = await _register_and_verify_partner(
        client,
        admin_hdr,
        email="p1@medibridge.app",
        phone="+919855555501",
        name="Sri Ganesh Medicals",
        dl="DL-P1-2026",
    )
    p2_hdr, p2_id = await _register_and_verify_partner(
        client,
        admin_hdr,
        email="p2@medibridge.app",
        phone="+919855555502",
        name="HealthPlus Chemists",
        dl="DL-P2-2026",
    )

    # Create Cetirizine medicine (0 Hub stock)
    cat = (
        await client.post(
            "/api/v1/admin/categories",
            headers=admin_hdr,
            json={"name": "Allergy", "slug": "allergy"},
        )
    ).json()
    cet = (
        await client.post(
            "/api/v1/admin/medicines",
            headers=admin_hdr,
            json={
                "category_id": cat["id"],
                "sku": "CET-10",
                "brand_name": "Cetzine 10",
                "generic_name": "Cetirizine",
                "strength": "10 mg",
                "dosage_form": "TABLET",
                "pack_size": "Strip of 10",
                "manufacturer": "Dr Reddy",
                "mrp": "60.00",
                "selling_price": "56.00",
                "rx_required": False,
                "schedule_class": "OTC",
            },
        )
    ).json()

    exp_date = (utc_now().date() + timedelta(days=180)).isoformat()
    inv_p1 = (
        await client.post(
            "/api/v1/partner/inventory",
            headers=p1_hdr,
            json={
                "medicine_id": cet["id"],
                "batch_number": "P1-CET-01",
                "expiry_date": exp_date,
                "quantity": 10,
                "partner_price": "54.00",
            },
        )
    ).json()
    assert inv_p1["available_quantity"] == 10

    inv_p2 = (
        await client.post(
            "/api/v1/partner/inventory",
            headers=p2_hdr,
            json={
                "medicine_id": cet["id"],
                "batch_number": "P2-CET-01",
                "expiry_date": exp_date,
                "quantity": 8,
                "partner_price": "55.00",
            },
        )
    ).json()
    assert inv_p2["available_quantity"] == 8

    # Customer places OTC order for 2 packs -> Admin approves order
    cust_reg = (
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": "p_buyer@medibridge.app",
                "phone": "+919855555503",
                "full_name": "Buyer",
                "password": "StrongPass123",
                "role": "CUSTOMER",
            },
        )
    ).json()
    cust_hdr = {"Authorization": f"Bearer {cust_reg['access_token']}"}
    addr = (
        await client.post(
            "/api/v1/customers/me/addresses",
            headers=cust_hdr,
            json={
                "label": "Home",
                "recipient_name": "Buyer",
                "recipient_phone": "+919855555503",
                "address_line1": "12 MG Rd",
                "city": "Bengaluru",
                "state": "Karnataka",
                "postal_code": "560001",
            },
        )
    ).json()
    await client.post(
        "/api/v1/cart/items",
        headers=cust_hdr,
        json={"medicine_id": cet["id"], "quantity": 2},
    )
    order = (
        await client.post(
            "/api/v1/orders/checkout",
            headers=cust_hdr,
            json={"delivery_address_id": addr["id"], "payment_method": "COD"},
        )
    ).json()
    await client.post(
        f"/api/v1/admin/orders/{order['id']}/review",
        headers=admin_hdr,
        json={"decision": "APPROVED"},
    )
    order_item_id = order["items"][0]["id"]

    # 1. Admin sends sourcing request to Partner 1 -> Partner 1 REJECTS (Scenario 4)
    pr1 = (
        await client.post(
            "/api/v1/admin/procurement/requests",
            headers=admin_hdr,
            json={
                "order_id": order["id"],
                "partner_pharmacy_id": p1_id,
                "items": [{"order_item_id": order_item_id, "requested_qty": 2}],
            },
        )
    ).json()
    assert pr1["status"] == "SENT_TO_PARTNER"

    # Partner 2 cannot view or act on Partner 1's request (403)
    assert (
        await client.post(
            f"/api/v1/partner/requests/{pr1['id']}/reject",
            headers=p2_hdr,
            json={"reason": "Wrong partner"},
        )
    ).status_code == 403

    rej = await client.post(
        f"/api/v1/partner/requests/{pr1['id']}/reject",
        headers=p1_hdr,
        json={"reason": "Batch reserved for walk-in clinic"},
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "REJECTED"
    assert rej.json()["fulfilment_status"] == "STOCK_CHECK"

    # Verify ZERO stock reserved on Partner 1
    p1_inv_after_rej = (
        await client.get("/api/v1/partner/inventory", headers=p1_hdr)
    ).json()[0]
    assert p1_inv_after_rej["reserved_quantity"] == 0
    assert p1_inv_after_rej["available_quantity"] == 10

    # 2. Admin routes sourcing request to Partner 2 -> Partner 2 ACCEPTS -> reserves 2 units
    pr2 = (
        await client.post(
            "/api/v1/admin/procurement/requests",
            headers=admin_hdr,
            json={
                "order_id": order["id"],
                "partner_pharmacy_id": p2_id,
                "items": [{"order_item_id": order_item_id, "requested_qty": 2}],
            },
        )
    ).json()
    pr2_item_id = pr2["items"][0]["id"]

    acc = await client.post(
        f"/api/v1/partner/requests/{pr2['id']}/accept",
        headers=p2_hdr,
        json={
            "items": [
                {
                    "procurement_item_id": pr2_item_id,
                    "confirmed_qty": 2,
                    "confirmed_unit_price": "55.00",
                }
            ]
        },
    )
    assert acc.status_code == 200, acc.text
    assert acc.json()["status"] == "STOCK_RESERVED"

    p2_inv_reserved = (
        await client.get("/api/v1/partner/inventory", headers=p2_hdr)
    ).json()[0]
    assert p2_inv_reserved["reserved_quantity"] == 2
    assert p2_inv_reserved["available_quantity"] == 6

    # Partner 2 marks preparing & ready for pickup
    assert (
        await client.post(
            f"/api/v1/partner/requests/{pr2['id']}/preparing", headers=p2_hdr
        )
    ).status_code == 200
    assert (
        await client.post(
            f"/api/v1/partner/requests/{pr2['id']}/ready-for-pickup", headers=p2_hdr
        )
    ).status_code == 200

    # Handover MUST fail without an authorized pickup assignment (409)
    blocked_handover = await client.post(
        f"/api/v1/partner/requests/{pr2['id']}/handover", headers=p2_hdr
    )
    assert blocked_handover.status_code == 409

    # Simulate authorized delivery assignment attached to fulfilment -> handover succeeds & deducts stock!
    async with db_session_factory() as db:
        await db.execute(
            update(Fulfilment)
            .where(Fulfilment.id == uuid.UUID(pr2["fulfilment_id"]))
            .values(authorized_delivery_id=uuid.uuid4())
        )
        await db.commit()

    handover = await client.post(
        f"/api/v1/partner/requests/{pr2['id']}/handover", headers=p2_hdr
    )
    assert handover.status_code == 200, handover.text
    assert handover.json()["status"] == "PICKED_UP"
    assert handover.json()["fulfilment_status"] == "PICKED_UP"

    p2_inv_final = (
        await client.get("/api/v1/partner/inventory", headers=p2_hdr)
    ).json()[0]
    assert p2_inv_final["total_quantity"] == 6
    assert p2_inv_final["reserved_quantity"] == 0
    assert p2_inv_final["available_quantity"] == 6


async def test_partner_add_new_medicine_and_upload_photo(
    client: AsyncClient,
    seeded_admin_credentials: dict[str, str],
) -> None:
    admin_hdr = await _login_admin(client, seeded_admin_credentials)
    cat = (
        await client.post(
            "/api/v1/admin/categories",
            headers=admin_hdr,
            json={"name": "Vitamins", "slug": "vitamins"},
        )
    ).json()

    # Register an unapproved partner + a customer
    pending_reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "pending_p5@medibridge.app",
            "phone": "+919855555511",
            "full_name": "Pending Partner Owner",
            "password": "PartnerPass123",
            "role": "PARTNER_PHARMACY",
            "partner_details": {
                "pharmacy_name": "Sunrise Chemists",
                "legal_entity_name": "Sunrise Pharma LLP",
                "drug_license_number": "DL-SUN-2026",
                "address_line1": "22 MG Road",
                "city": "Bengaluru",
                "state": "Karnataka",
                "postal_code": "560001",
                "latitude": "12.976000",
                "longitude": "77.603000",
            },
        },
    )
    assert pending_reg.status_code == 201
    partner_hdr = {"Authorization": f"Bearer {pending_reg.json()['access_token']}"}
    partner_id = (
        await client.get("/api/v1/partner/profile", headers=partner_hdr)
    ).json()["id"]

    cust_reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "cust_p5@medibridge.app",
            "phone": "+919855555512",
            "full_name": "Customer Checker",
            "password": "StrongPass123",
            "role": "CUSTOMER",
        },
    )
    cust_hdr = {"Authorization": f"Bearer {cust_reg.json()['access_token']}"}

    png_bytes = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc`\x00\x00"
        b"\x00\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    med_body = {
        "category_id": cat["id"],
        "sku": "PRT-VITD-60K",
        "brand_name": "D-Rise 60K Capsule",
        "generic_name": "Cholecalciferol",
        "strength": "60000 IU",
        "dosage_form": "CAPSULE",
        "pack_size": "Strip of 4 capsules",
        "manufacturer": "USV Pharma",
        "mrp": "140.00",
        "selling_price": "125.00",
        "rx_required": False,
        "schedule_class": "OTC",
    }

    # Unapproved partner and customer cannot upload partner photos or create medicines
    assert (
        await client.post(
            "/api/v1/partner/medicines/upload-image",
            headers=partner_hdr,
            files={"file": ("tab.png", png_bytes, "image/png")},
        )
    ).status_code == 403
    assert (
        await client.post(
            "/api/v1/partner/medicines", headers=partner_hdr, json=med_body
        )
    ).status_code == 403
    assert (
        await client.post(
            "/api/v1/partner/medicines", headers=cust_hdr, json=med_body
        )
    ).status_code == 403

    # Approve partner via admin -> image upload + tablet create + stock batch succeed
    assert (
        await client.post(
            f"/api/v1/admin/partners/{partner_id}/verify",
            headers=admin_hdr,
            json={"decision": "APPROVED"},
        )
    ).status_code == 200

    # Invalid file rejected with 415
    assert (
        await client.post(
            "/api/v1/partner/medicines/upload-image",
            headers=partner_hdr,
            files={"file": ("bad.txt", b"not-a-photo", "text/plain")},
        )
    ).status_code == 415

    up = await client.post(
        "/api/v1/partner/medicines/upload-image",
        headers=partner_hdr,
        files={"file": ("drise.png", png_bytes, "image/png")},
    )
    assert up.status_code == 201, up.text
    image_url = up.json()["image_url"]
    assert image_url.startswith("/api/v1/medicines/images/")

    served = await client.get(image_url)
    assert served.status_code == 200
    assert served.content == png_bytes

    med_body["images"] = [
        {
            "image_url": image_url,
            "alt_text": "D-Rise 60K",
            "is_primary": True,
            "sort_order": 0,
        }
    ]
    created_med = await client.post(
        "/api/v1/partner/medicines", headers=partner_hdr, json=med_body
    )
    assert created_med.status_code == 201, created_med.text
    med_id = created_med.json()["id"]
    assert created_med.json()["images"][0]["image_url"] == image_url

    # Partner immediately stocks the newly created tablet
    inv = await client.post(
        "/api/v1/partner/inventory",
        headers=partner_hdr,
        json={
            "medicine_id": med_id,
            "batch_number": "SUN-DRISE-01",
            "expiry_date": (utc_now().date() + timedelta(days=180)).isoformat(),
            "quantity": 15,
            "partner_price": "120.00",
        },
    )
    assert inv.status_code == 201, inv.text
    assert inv.json()["medicine_id"] == med_id
    assert inv.json()["available_quantity"] == 15
