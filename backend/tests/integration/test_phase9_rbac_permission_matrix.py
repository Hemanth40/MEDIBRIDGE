"""Phase 9 permission matrix, cross-tenant isolation, and secret hygiene verification tests."""

from pathlib import Path
import uuid

from httpx import AsyncClient


async def _register_user(
    client: AsyncClient,
    *,
    email: str,
    phone: str,
    role: str,
    extra: dict | None = None,
) -> dict[str, str]:
    payload: dict = {
        "email": email,
        "phone": phone,
        "full_name": f"{role} Tester",
        "password": "StrongPass123",
        "role": role,
    }
    if extra:
        payload.update(extra)
    resp = await client.post("/api/v1/auth/register", json=payload)
    assert resp.status_code == 201, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def test_cross_role_rbac_isolation_matrix_and_unauth_rejection(
    client: AsyncClient,
    seeded_admin_credentials: dict[str, str],
) -> None:
    """Verify backend RBAC rejects unauthorized callers across every domain endpoint."""
    fake_id = uuid.uuid4()

    # Unauthenticated calls MUST return 401 across protected resources
    unauth_endpoints = [
        ("GET", "/api/v1/customers/me/profile"),
        ("GET", "/api/v1/cart"),
        ("GET", "/api/v1/orders"),
        ("GET", "/api/v1/prescriptions/mine"),
        ("GET", "/api/v1/admin/orders"),
        ("GET", "/api/v1/admin/customers"),
        ("GET", "/api/v1/admin/reports/summary"),
        ("GET", "/api/v1/admin/inventory/hub"),
        ("GET", "/api/v1/partner/dashboard"),
        ("GET", "/api/v1/partner/requests"),
        ("GET", "/api/v1/partner/settlements"),
        ("GET", "/api/v1/delivery/dashboard"),
        ("GET", "/api/v1/notifications"),
    ]
    for method, path in unauth_endpoints:
        res = await client.request(method, path)
        assert res.status_code == 401, f"Expected 401 for {method} {path}, got {res.status_code}"

    # Register Customer, Partner, and Delivery Partner
    cust_hdr = await _register_user(
        client, email="p9_cust@medibridge.app", phone="+919811110001", role="CUSTOMER"
    )
    partner_hdr = await _register_user(
        client,
        email="p9_partner@medibridge.app",
        phone="+919811110002",
        role="PARTNER_PHARMACY",
        extra={
            "partner_details": {
                "pharmacy_name": "Matrix Medicals",
                "legal_entity_name": "Matrix Health Pvt Ltd",
                "drug_license_number": "DL-P9-001",
                "address_line1": "1 Test Ave",
                "city": "Bengaluru",
                "state": "Karnataka",
                "postal_code": "560001",
                "latitude": "12.971600",
                "longitude": "77.594600",
            }
        },
    )
    driver_hdr = await _register_user(
        client,
        email="p9_driver@medibridge.app",
        phone="+919811110003",
        role="DELIVERY_PARTNER",
        extra={
            "delivery_details": {
                "vehicle_type": "BIKE",
                "vehicle_registration": "KA01M999",
                "driving_license_number": "DL-DRV-P9-001",
            }
        },
    )

    # Customer blocked (403) from Admin, Partner, and Delivery endpoints
    for method, path in [
        ("GET", "/api/v1/admin/orders"),
        ("GET", "/api/v1/admin/customers"),
        ("GET", "/api/v1/admin/reports/summary"),
        ("GET", "/api/v1/admin/refunds"),
        ("GET", "/api/v1/admin/settlements"),
        ("GET", "/api/v1/admin/audit-logs"),
        ("GET", "/api/v1/admin/inventory/hub"),
        ("GET", "/api/v1/partner/dashboard"),
        ("GET", "/api/v1/partner/inventory"),
        ("GET", "/api/v1/partner/settlements"),
        ("GET", "/api/v1/delivery/dashboard"),
    ]:
        res = await client.request(method, path, headers=cust_hdr)
        assert res.status_code == 403, f"Customer accessed {method} {path}: {res.status_code}"

    # Partner blocked (403) from Customer shopping, Admin, and Delivery endpoints
    for method, path in [
        ("GET", "/api/v1/cart"),
        ("GET", "/api/v1/orders"),
        ("GET", "/api/v1/admin/orders"),
        ("GET", "/api/v1/admin/reports/summary"),
        ("GET", "/api/v1/delivery/dashboard"),
        ("POST", f"/api/v1/admin/partners/{fake_id}/verify"),
    ]:
        res = await client.request(method, path, headers=partner_hdr)
        assert res.status_code == 403, f"Partner accessed {method} {path}: {res.status_code}"

    # Delivery Partner blocked (403) from Customer OTP/cart, Admin, and Partner endpoints
    for method, path in [
        ("GET", "/api/v1/cart"),
        ("GET", "/api/v1/admin/orders"),
        ("GET", "/api/v1/admin/reports/summary"),
        ("GET", "/api/v1/partner/dashboard"),
        ("GET", f"/api/v1/orders/{fake_id}/packages/{fake_id}/pod-otp"),
        ("POST", f"/api/v1/admin/deliveries/{fake_id}/assign"),
    ]:
        res = await client.request(method, path, headers=driver_hdr)
        assert res.status_code == 403, f"Driver accessed {method} {path}: {res.status_code}"

    # Admin login succeeds & accesses reports
    adm_resp = await client.post(
        "/api/v1/auth/login",
        json={
            "identifier": seeded_admin_credentials["email"],
            "password": seeded_admin_credentials["password"],
        },
    )
    assert adm_resp.status_code == 200
    adm_hdr = {"Authorization": f"Bearer {adm_resp.json()['access_token']}"}
    assert (await client.get("/api/v1/admin/reports/summary", headers=adm_hdr)).status_code == 200


def test_mobile_repo_contains_no_private_server_secrets() -> None:
    """Verify Gemini API key, DB URLs, JWT, OTP, and Webhook secrets are excluded from mobile client files."""
    repo_root = Path(__file__).resolve().parents[3]
    mobile_root = repo_root / "mobile"
    forbidden_markers = [
        "GEMINI_API_KEY",
        "JWT_SECRET_KEY",
        "OTP_HMAC_SECRET",
        "PAYMENT_WEBHOOK_SECRET",
        "neon.tech",
        "postgresql+asyncpg",
    ]
    checked = 0
    for ext in ("*.ts", "*.tsx", "*.json", "*.env", "*.env.example"):
        for file_path in mobile_root.rglob(ext):
            if "node_modules" in file_path.parts or ".expo" in file_path.parts:
                continue
            content = file_path.read_text(encoding="utf-8", errors="ignore")
            checked += 1
            for marker in forbidden_markers:
                assert marker not in content, f"Forbidden secret marker {marker} found in {file_path}"
    assert checked > 0
