"""Integration tests for Phase 1 Auth, RBAC, Admin Verification, and Customer Addresses."""

from httpx import AsyncClient


async def _register_customer(
    client: AsyncClient,
    *,
    email: str = "hemanth@medibridge.app",
    phone: str = "+919876543210",
    password: str = "StrongPass123",
) -> dict:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "phone": phone,
            "full_name": "Hemanth Kumar",
            "password": password,
            "role": "CUSTOMER",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _register_partner(client: AsyncClient) -> dict:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "srigansh@medibridge.app",
            "phone": "+919876543211",
            "full_name": "Sri Ganesh Owner",
            "password": "PartnerPass123",
            "role": "PARTNER_PHARMACY",
            "partner_details": {
                "pharmacy_name": "Sri Ganesh Medicals",
                "legal_entity_name": "Sri Ganesh Healthcare LLP",
                "drug_license_number": "KA-BLR-DL-2026-101",
                "address_line1": "42 MG Road",
                "city": "Bengaluru",
                "state": "Karnataka",
                "postal_code": "560001",
                "latitude": "12.975600",
                "longitude": "77.606600",
            },
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _register_delivery(client: AsyncClient) -> dict:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "ravi@medibridge.app",
            "phone": "+919876543212",
            "full_name": "Ravi Kumar",
            "password": "DriverPass123",
            "role": "DELIVERY_PARTNER",
            "delivery_details": {
                "vehicle_type": "SCOOTER",
                "vehicle_registration": "KA01AB1234",
                "driving_license_number": "KA012026000999",
            },
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_health_endpoints(client: AsyncClient) -> None:
    res = await client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


async def test_admin_self_registration_is_forbidden(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "fakeadmin@medibridge.app",
            "phone": "+919876543299",
            "full_name": "Attacker",
            "password": "AttackerPass123",
            "role": "ADMIN_PHARMACIST",
        },
    )
    assert resp.status_code == 422


async def test_register_duplicate_conflict_and_login_by_phone(client: AsyncClient) -> None:
    await _register_customer(client)
    dup = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "hemanth@medibridge.app",
            "phone": "+919876543288",
            "full_name": "Duplicate",
            "password": "StrongPass123",
            "role": "CUSTOMER",
        },
    )
    assert dup.status_code == 409

    login_phone = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "+919876543210", "password": "StrongPass123"},
    )
    assert login_phone.status_code == 200
    data = login_phone.json()
    assert data["user"]["active_role"] == "CUSTOMER"
    assert data["access_token"]


async def test_refresh_token_rotation_replay_detection_and_logout(client: AsyncClient) -> None:
    tokens = await _register_customer(client)
    old_refresh = tokens["refresh_token"]

    refreshed = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": old_refresh},
    )
    assert refreshed.status_code == 200
    new_tokens = refreshed.json()
    assert new_tokens["refresh_token"] != old_refresh

    # Reusing already rotated refresh token must fail AND revoke the rotated session.
    replay = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": old_refresh},
    )
    assert replay.status_code == 401

    compromised_chain = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": new_tokens["refresh_token"]},
    )
    assert compromised_chain.status_code == 401

    # Fresh login + explicit logout
    relogin = (
        await client.post(
            "/api/v1/auth/login",
            json={"identifier": "hemanth@medibridge.app", "password": "StrongPass123"},
        )
    ).json()
    logout_res = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {relogin['access_token']}"},
        json={"refresh_token": relogin["refresh_token"]},
    )
    assert logout_res.status_code == 200

    after_logout = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": relogin["refresh_token"]},
    )
    assert after_logout.status_code == 401


async def test_forgot_and_reset_password_revokes_existing_sessions(client: AsyncClient) -> None:
    tokens = await _register_customer(client)
    forgot = await client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "hemanth@medibridge.app"},
    )
    assert forgot.status_code == 200
    reset_token = forgot.json()["dev_reset_token"]
    assert reset_token

    reset = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": "NewStrongPass999"},
    )
    assert reset.status_code == 200

    # Old refresh token was revoked during password reset
    old_refresh = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert old_refresh.status_code == 401

    # Old password fails, new password succeeds
    old_login = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "hemanth@medibridge.app", "password": "StrongPass123"},
    )
    assert old_login.status_code == 401

    new_login = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "hemanth@medibridge.app", "password": "NewStrongPass999"},
    )
    assert new_login.status_code == 200


async def test_rbac_role_isolation_and_admin_verification_workflow(
    client: AsyncClient, seeded_admin_credentials: dict[str, str]
) -> None:
    cust = await _register_customer(client)
    partner = await _register_partner(client)
    driver = await _register_delivery(client)

    admin_login = (
        await client.post(
            "/api/v1/auth/login",
            json={
                "identifier": seeded_admin_credentials["email"],
                "password": seeded_admin_credentials["password"],
            },
        )
    ).json()

    cust_hdr = {"Authorization": f"Bearer {cust['access_token']}"}
    partner_hdr = {"Authorization": f"Bearer {partner['access_token']}"}
    driver_hdr = {"Authorization": f"Bearer {driver['access_token']}"}
    admin_hdr = {"Authorization": f"Bearer {admin_login['access_token']}"}

    # Cross-role access must be strictly forbidden (403)
    assert (await client.get("/api/v1/admin/audit-logs", headers=cust_hdr)).status_code == 403
    assert (await client.get("/api/v1/admin/partners", headers=partner_hdr)).status_code == 403
    assert (await client.get("/api/v1/partner/profile", headers=cust_hdr)).status_code == 403
    assert (await client.get("/api/v1/delivery/profile", headers=partner_hdr)).status_code == 403
    assert (await client.get("/api/v1/customers/me/profile", headers=driver_hdr)).status_code == 403

    # Partner & Driver own profiles load as PENDING initially
    partner_profile = await client.get("/api/v1/partner/profile", headers=partner_hdr)
    assert partner_profile.status_code == 200
    assert partner_profile.json()["verification_status"] == "PENDING"
    partner_id = partner_profile.json()["id"]

    driver_profile = await client.get("/api/v1/delivery/profile", headers=driver_hdr)
    assert driver_profile.status_code == 200
    assert driver_profile.json()["verification_status"] == "PENDING"
    driver_id = driver_profile.json()["id"]

    # Non-admin cannot verify partner
    assert (
        await client.post(
            f"/api/v1/admin/partners/{partner_id}/verify",
            headers=partner_hdr,
            json={"decision": "APPROVED"},
        )
    ).status_code == 403

    # Admin verifies partner & driver
    verify_partner = await client.post(
        f"/api/v1/admin/partners/{partner_id}/verify",
        headers=admin_hdr,
        json={"decision": "APPROVED", "reason": "License validated"},
    )
    assert verify_partner.status_code == 200
    assert verify_partner.json()["verification_status"] == "APPROVED"

    verify_driver = await client.post(
        f"/api/v1/admin/delivery-partners/{driver_id}/verify",
        headers=admin_hdr,
        json={"decision": "APPROVED"},
    )
    assert verify_driver.status_code == 200
    assert verify_driver.json()["verification_status"] == "APPROVED"

    # Admin can inspect audit trail
    audits = await client.get("/api/v1/admin/audit-logs", headers=admin_hdr)
    assert audits.status_code == 200
    actions = {entry["action"] for entry in audits.json()}
    assert "PARTNER_VERIFICATION_UPDATED" in actions
    assert "DELIVERY_PARTNER_VERIFICATION_UPDATED" in actions


async def test_customer_profile_and_multi_address_default_invariant(
    client: AsyncClient,
) -> None:
    cust = await _register_customer(client)
    hdr = {"Authorization": f"Bearer {cust['access_token']}"}

    prof = await client.patch(
        "/api/v1/customers/me/profile",
        headers=hdr,
        json={"blood_group": "O+", "preferred_theme": "light"},
    )
    assert prof.status_code == 200
    assert prof.json()["blood_group"] == "O+"
    assert prof.json()["preferred_theme"] == "light"

    # Address 1 becomes default automatically
    addr1 = (
        await client.post(
            "/api/v1/customers/me/addresses",
            headers=hdr,
            json={
                "label": "Home",
                "recipient_name": "Hemanth Kumar",
                "recipient_phone": "+919876543210",
                "address_line1": "14 Residency Road",
                "city": "Bengaluru",
                "state": "Karnataka",
                "postal_code": "560025",
                "latitude": "12.971599",
                "longitude": "77.594563",
            },
        )
    ).json()
    assert addr1["is_default"] is True

    # Address 2 created as default replaces address 1 cleanly
    addr2 = (
        await client.post(
            "/api/v1/customers/me/addresses",
            headers=hdr,
            json={
                "label": "Work",
                "recipient_name": "Hemanth Kumar",
                "recipient_phone": "+919876543210",
                "address_line1": "99 Indiranagar 100ft Rd",
                "city": "Bengaluru",
                "state": "Karnataka",
                "postal_code": "560038",
                "is_default": True,
            },
        )
    ).json()
    assert addr2["is_default"] is True

    all_addrs = (await client.get("/api/v1/customers/me/addresses", headers=hdr)).json()
    defaults = [a["id"] for a in all_addrs if a["is_default"]]
    assert defaults == [addr2["id"]]

    # Deleting default address promotes remaining address to default
    del_res = await client.delete(f"/api/v1/customers/me/addresses/{addr2['id']}", headers=hdr)
    assert del_res.status_code == 204
    remaining = (await client.get("/api/v1/customers/me/addresses", headers=hdr)).json()
    assert len(remaining) == 1
    assert remaining[0]["id"] == addr1["id"]
    assert remaining[0]["is_default"] is True


async def test_login_rate_limiting_enforced(client: AsyncClient) -> None:
    for _ in range(12):
        resp = await client.post(
            "/api/v1/auth/login",
            json={"identifier": "nobody@medibridge.app", "password": "BadPassword1"},
        )
        assert resp.status_code == 401

    limited = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "nobody@medibridge.app", "password": "BadPassword1"},
    )
    assert limited.status_code == 429


async def test_admin_customers_directory_and_readable_audit_logs(
    client: AsyncClient,
    seeded_admin_credentials: dict[str, str],
) -> None:
    cust = await _register_user_with_retry(
        client,
        email="dir_customer@medibridge.app",
        phone="+919822220001",
        full_name="Meera Krishnan",
    ) if "_register_user_with_retry" in globals() else await _register_customer(client)
    cust_hdr = {"Authorization": f"Bearer {cust['access_token']}"}
    await client.post(
        "/api/v1/customers/me/addresses",
        headers=cust_hdr,
        json={
            "label": "Home",
            "recipient_name": "Customer One",
            "recipient_phone": "+919822220001",
            "address_line1": "12 MG Road",
            "city": "Bengaluru",
            "state": "Karnataka",
            "postal_code": "560001",
            "is_default": True,
        },
    )

    adm_login = await client.post(
        "/api/v1/auth/login",
        json={
            "identifier": seeded_admin_credentials["email"],
            "password": seeded_admin_credentials["password"],
        },
    )
    assert adm_login.status_code == 200
    adm_hdr = {"Authorization": f"Bearer {adm_login.json()['access_token']}"}

    # Customer cannot view admin directory
    assert (await client.get("/api/v1/admin/customers", headers=cust_hdr)).status_code == 403

    cust_list = await client.get("/api/v1/admin/customers", headers=adm_hdr)
    assert cust_list.status_code == 200
    rows = cust_list.json()
    assert len(rows) >= 1
    target = next(r for r in rows if r["id"] == cust["user"]["id"])
    assert target["default_city"] == "Bengaluru"
    assert target["address_count"] == 1
    assert target["is_active"] is True

    toggle = await client.patch(
        f"/api/v1/admin/customers/{target['id']}/status",
        headers=adm_hdr,
        json={"is_active": False, "reason": "Verification hold"},
    )
    assert toggle.status_code == 200
    assert toggle.json()["is_active"] is False

    logs = await client.get("/api/v1/admin/audit-logs?exclude_logins=true", headers=adm_hdr)
    assert logs.status_code == 200
    log_items = logs.json()
    assert any(item["action"] == "CUSTOMER_STATUS_UPDATED" and item["summary"] and item["actor_name"] for item in log_items)
    assert all(item["action"] != "USER_LOGIN" for item in log_items)
