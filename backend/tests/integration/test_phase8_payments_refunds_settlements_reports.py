"""Integration tests for Phase 8 payments, webhook idempotency, refunds, settlements, reports, and notifications."""

from datetime import timedelta
from decimal import Decimal
import json
import uuid

from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import utc_now
from app.modules.payments.models import Payment, PaymentTransaction
from app.modules.payments.service import compute_webhook_signature


async def _login(client: AsyncClient, email: str, password: str) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/login", json={"identifier": email, "password": password}
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def test_webhook_idempotency_refunds_partner_settlements_reports_and_notifications(
    db_session_factory: async_sessionmaker[AsyncSession],
    client: AsyncClient,
    seeded_admin_credentials: dict[str, str],
) -> None:
    admin_hdr = await _login(
        client, seeded_admin_credentials["email"], seeded_admin_credentials["password"]
    )

    # Register & approve partner + driver
    p_reg = (
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": "p8_partner@medibridge.app",
                "phone": "+919822220001",
                "full_name": "Settlement Partner",
                "password": "PartnerPass123",
                "role": "PARTNER_PHARMACY",
                "partner_details": {
                    "pharmacy_name": "Apex Medicals",
                    "legal_entity_name": "Apex Retail Pvt Ltd",
                    "drug_license_number": "DL-P8-01",
                    "address_line1": "15 Brigade Rd",
                    "city": "Bengaluru",
                    "state": "Karnataka",
                    "postal_code": "560001",
                    "latitude": "12.971800",
                    "longitude": "77.606800",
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
                "email": "p8_driver@medibridge.app",
                "phone": "+919822220002",
                "full_name": "Raju Rider",
                "password": "RiderPass123",
                "role": "DELIVERY_PARTNER",
                "delivery_details": {
                    "vehicle_type": "SCOOTER",
                    "vehicle_registration": "KA01P801",
                    "driving_license_number": "DL-DRV-P8-01",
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
            json={"name": "Vitamins", "slug": "vit-p8"},
        )
    ).json()
    med = (
        await client.post(
            "/api/v1/admin/medicines",
            headers=admin_hdr,
            json={
                "category_id": cat["id"],
                "sku": "P8-VIT",
                "brand_name": "VitaBoost",
                "generic_name": "Multivitamin",
                "strength": "500 mg",
                "dosage_form": "TABLET",
                "pack_size": "Strip of 10",
                "manufacturer": "Cipla",
                "mrp": "120.00",
                "selling_price": "100.00",
                "rx_required": False,
                "schedule_class": "OTC",
            },
        )
    ).json()
    exp = (utc_now().date() + timedelta(days=180)).isoformat()
    await client.post(
        "/api/v1/partner/inventory",
        headers=p_hdr,
        json={
            "medicine_id": med["id"],
            "batch_number": "P8-B1",
            "expiry_date": exp,
            "quantity": 10,
            "partner_price": "100.00",
        },
    )

    # Customers 1 & 2
    c1 = (
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": "p8_c1@medibridge.app",
                "phone": "+919822220003",
                "full_name": "Buyer One",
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
                "email": "p8_c2@medibridge.app",
                "phone": "+919822220004",
                "full_name": "Buyer Two",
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
                "recipient_name": "Buyer One",
                "recipient_phone": "+919822220003",
                "address_line1": "20 Church St",
                "city": "Bengaluru",
                "state": "Karnataka",
                "postal_code": "560001",
                "latitude": "12.975000",
                "longitude": "77.605000",
            },
        )
    ).json()

    # 1. Order A: Webhook Signature & Duplicate Idempotency (Scenario 12) + Cancel -> Refund
    await client.post(
        "/api/v1/cart/items",
        headers=c1_hdr,
        json={"medicine_id": med["id"], "quantity": 1},
    )
    order_a = (
        await client.post(
            "/api/v1/orders/checkout",
            headers=c1_hdr,
            json={"delivery_address_id": addr["id"], "payment_method": "GATEWAY"},
        )
    ).json()
    init = await client.post(
        f"/api/v1/payments/orders/{order_a['id']}/initiate",
        headers=c1_hdr,
        json={"idempotency_key": f"idem-a-{order_a['id']}"},
    )
    assert init.status_code == 201
    gw_ref = init.json()["gateway_order_ref"]

    wh_body = json.dumps(
        {
            "event_id": f"evt_cap_{order_a['id']}",
            "event_type": "payment.captured",
            "gateway_order_ref": gw_ref,
            "order_id": order_a["id"],
            "amount": order_a["total_amount"],
        }
    ).encode("utf-8")

    # Bad signature rejected (401)
    bad_wh = await client.post(
        "/api/v1/payments/webhooks/testpay",
        content=wh_body,
        headers={
            "Content-Type": "application/json",
            "X-MediBridge-Signature": "deadbeef",
        },
    )
    assert bad_wh.status_code == 401

    sig = compute_webhook_signature(wh_body)
    ok_wh1 = await client.post(
        "/api/v1/payments/webhooks/testpay",
        content=wh_body,
        headers={"Content-Type": "application/json", "X-MediBridge-Signature": sig},
    )
    assert ok_wh1.status_code == 200
    assert ok_wh1.json()["processed"] is True
    assert ok_wh1.json()["duplicate"] is False
    assert ok_wh1.json()["payment_status"] == "CAPTURED"

    # Duplicate webhook MUST NOT duplicate PaymentTransaction!
    ok_wh2 = await client.post(
        "/api/v1/payments/webhooks/testpay",
        content=wh_body,
        headers={"Content-Type": "application/json", "X-MediBridge-Signature": sig},
    )
    assert ok_wh2.status_code == 200
    assert ok_wh2.json()["processed"] is False
    assert ok_wh2.json()["duplicate"] is True

    async with db_session_factory() as db:
        pay_cnt = await db.scalar(
            select(func.count(Payment.id)).where(
                Payment.order_id == uuid.UUID(order_a["id"])
            )
        )
        tx_cnt = await db.scalar(
            select(func.count(PaymentTransaction.id)).where(
                PaymentTransaction.external_event_id == f"evt_cap_{order_a['id']}"
            )
        )
        assert pay_cnt == 1
        assert tx_cnt == 1

    # Customer 1 cancels captured Order A -> REFUND_PENDING -> Admin processes Refund -> REFUNDED
    cancel_a = (
        await client.post(
            f"/api/v1/orders/{order_a['id']}/cancel",
            headers=c1_hdr,
            json={"reason": "No longer required"},
        )
    ).json()
    assert cancel_a["status"] == "REFUND_PENDING"

    refunds = (await client.get("/api/v1/admin/refunds", headers=admin_hdr)).json()
    assert len(refunds) == 1
    assert refunds[0]["status"] == "PENDING"

    proc_ref = await client.post(
        f"/api/v1/admin/refunds/{refunds[0]['id']}/process",
        headers=admin_hdr,
        json={"external_refund_ref": "REF-TEST-888"},
    )
    assert proc_ref.status_code == 200
    assert proc_ref.json()["status"] == "PROCESSED"

    a_after_ref = (
        await client.get(f"/api/v1/orders/{order_a['id']}", headers=c1_hdr)
    ).json()
    assert a_after_ref["status"] == "REFUNDED"
    assert a_after_ref["payment_status"] == "REFUNDED"

    # 2. Order B: Partner Fulfilled + Delivered via OTP -> Settlement Accrued & Settled + COD Collection + Notifications + Reports
    await client.post(
        "/api/v1/cart/items",
        headers=c1_hdr,
        json={"medicine_id": med["id"], "quantity": 2},
    )
    order_b = (
        await client.post(
            "/api/v1/orders/checkout",
            headers=c1_hdr,
            json={"delivery_address_id": addr["id"], "payment_method": "COD"},
        )
    ).json()
    await client.post(
        f"/api/v1/admin/orders/{order_b['id']}/review",
        headers=admin_hdr,
        json={"decision": "APPROVED"},
    )
    alloc_b = (
        await client.post(
            f"/api/v1/admin/orders/{order_b['id']}/allocate",
            headers=admin_hdr,
            json={},
        )
    ).json()
    pkg_id = alloc_b["packages"][0]["id"]

    p_reqs = (await client.get("/api/v1/partner/requests", headers=p_hdr)).json()
    await client.post(
        f"/api/v1/partner/requests/{p_reqs[0]['id']}/accept",
        headers=p_hdr,
        json={
            "items": [
                {
                    "procurement_item_id": p_reqs[0]["items"][0]["id"],
                    "confirmed_qty": 2,
                    "confirmed_unit_price": "100.00",
                }
            ]
        },
    )
    await client.post(
        f"/api/v1/partner/requests/{p_reqs[0]['id']}/ready-for-pickup",
        headers=p_hdr,
    )
    del_b = (
        await client.post(
            f"/api/v1/admin/deliveries/{pkg_id}/assign",
            headers=admin_hdr,
            json={"delivery_partner_id": d_prof["id"]},
        )
    ).json()
    await client.post(
        f"/api/v1/delivery/assignments/{del_b['active_assignment_id']}/accept",
        headers=d_hdr,
    )
    await client.post(
        f"/api/v1/delivery/deliveries/{del_b['id']}/arrived-pickup", headers=d_hdr
    )
    await client.post(
        f"/api/v1/delivery/deliveries/{del_b['id']}/confirm-pickup", headers=d_hdr
    )
    await client.post(
        f"/api/v1/delivery/deliveries/{del_b['id']}/start-transit", headers=d_hdr
    )
    await client.post(
        f"/api/v1/delivery/deliveries/{del_b['id']}/arrived-customer", headers=d_hdr
    )
    otp = (
        await client.get(
            f"/api/v1/orders/{order_b['id']}/packages/{pkg_id}/pod-otp",
            headers=c1_hdr,
        )
    ).json()["otp"]
    done_b = await client.post(
        f"/api/v1/delivery/deliveries/{del_b['id']}/verify-pod",
        headers=d_hdr,
        json={"otp": otp},
    )
    assert done_b.status_code == 200

    # COD recorded as CAPTURED on order_b!
    b_billing = (
        await client.get(f"/api/v1/payments/orders/{order_b['id']}", headers=c1_hdr)
    ).json()
    assert b_billing["payment_status"] == "CAPTURED"
    assert b_billing["payments"][0]["method"] == "COD"

    # Partner settlement accrued (2 * 100 = 200 gross, 10 commission, 190 net)!
    p_settles = (
        await client.get("/api/v1/partner/settlements", headers=p_hdr)
    ).json()
    assert len(p_settles) == 1
    assert Decimal(p_settles[0]["gross_amount"]) == Decimal("200.00")
    assert Decimal(p_settles[0]["commission_amount"]) == Decimal("10.00")
    assert Decimal(p_settles[0]["net_payable"]) == Decimal("190.00")
    assert p_settles[0]["status"] == "PENDING"

    settled = await client.post(
        f"/api/v1/admin/settlements/{p_settles[0]['id']}/status",
        headers=admin_hdr,
        json={"status": "SETTLED"},
    )
    assert settled.status_code == 200
    assert settled.json()["status"] == "SETTLED"

    # Notifications & RBAC isolation
    c1_notifs = (await client.get("/api/v1/notifications", headers=c1_hdr)).json()
    assert c1_notifs["unread_count"] >= 3
    first_nid = c1_notifs["items"][0]["id"]
    assert (
        await client.post(f"/api/v1/notifications/{first_nid}/read", headers=c2_hdr)
    ).status_code == 403
    assert (
        await client.post(f"/api/v1/notifications/{first_nid}/read", headers=c1_hdr)
    ).status_code == 200

    # Operational Reports (Admin-only)
    assert (
        await client.get("/api/v1/admin/reports/summary", headers=c1_hdr)
    ).status_code == 403
    rep = (
        await client.get("/api/v1/admin/reports/summary", headers=admin_hdr)
    ).json()
    assert rep["orders"]["total_orders"] == 2
    assert rep["orders"]["completed"] == 1
    assert rep["orders"]["refunded"] == 1
    assert Decimal(rep["revenue"]["cod_captured"]) == Decimal("230.00")
    assert Decimal(rep["revenue"]["refunded_amount"]) == Decimal("130.00")
    assert Decimal(rep["partner_sourcing"]["settlements_settled"]) == Decimal("190.00")
    assert rep["delivery_performance"]["otp_verified_count"] == 1
