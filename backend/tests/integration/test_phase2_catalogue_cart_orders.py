"""Integration tests for Phase 2: medicines, discovery filters, cart, checkout, and order state machine."""

from httpx import AsyncClient


async def _login_admin(client: AsyncClient, creds: dict[str, str]) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"identifier": creds["email"], "password": creds["password"]},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def _register_customer_with_address(
    client: AsyncClient, *, email: str, phone: str
) -> tuple[dict[str, str], str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "phone": phone,
            "full_name": "Customer User",
            "password": "CustomerPass123",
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
            "recipient_name": "Customer User",
            "recipient_phone": phone,
            "address_line1": "12 MG Road",
            "city": "Bengaluru",
            "state": "Karnataka",
            "postal_code": "560001",
            "latitude": "12.971600",
            "longitude": "77.594600",
        },
    )
    assert addr.status_code == 201, addr.text
    return hdr, addr.json()["id"]


async def _seed_sample_medicines(
    client: AsyncClient, admin_hdr: dict[str, str]
) -> dict[str, str]:
    cat_otc = (
        await client.post(
            "/api/v1/admin/categories",
            headers=admin_hdr,
            json={"name": "Fever & Pain", "slug": "fever-pain", "sort_order": 1},
        )
    ).json()
    cat_abx = (
        await client.post(
            "/api/v1/admin/categories",
            headers=admin_hdr,
            json={"name": "Antibiotics", "slug": "antibiotics", "sort_order": 2},
        )
    ).json()

    para = (
        await client.post(
            "/api/v1/admin/medicines",
            headers=admin_hdr,
            json={
                "category_id": cat_otc["id"],
                "sku": "PARA-500",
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
                "ingredients": [
                    {"ingredient_name": "Acetaminophen", "strength_value": "500 mg"}
                ],
            },
        )
    ).json()

    amox = (
        await client.post(
            "/api/v1/admin/medicines",
            headers=admin_hdr,
            json={
                "category_id": cat_abx["id"],
                "sku": "AMOX-500",
                "brand_name": "Mox 500",
                "generic_name": "Amoxicillin",
                "strength": "500 mg",
                "dosage_form": "CAPSULE",
                "pack_size": "Strip of 10 capsules",
                "manufacturer": "Sun Pharma",
                "mrp": "135.00",
                "selling_price": "120.00",
                "rx_required": True,
                "schedule_class": "H",
                "ingredients": [
                    {"ingredient_name": "Amoxicillin Trihydrate", "strength_value": "500 mg"}
                ],
            },
        )
    ).json()
    return {"para_id": para["id"], "amox_id": amox["id"], "cat_otc_id": cat_otc["id"]}


async def test_catalogue_rbac_search_filters_and_suggestions(
    client: AsyncClient, seeded_admin_credentials: dict[str, str]
) -> None:
    admin_hdr = await _login_admin(client, seeded_admin_credentials)
    cust_hdr, _ = await _register_customer_with_address(
        client, email="buyer1@medibridge.app", phone="+919811111101"
    )

    # Customer cannot create categories or medicines
    assert (
        await client.post(
            "/api/v1/admin/categories",
            headers=cust_hdr,
            json={"name": "Fake", "slug": "fake"},
        )
    ).status_code == 403

    seeded = await _seed_sample_medicines(client, admin_hdr)

    # Search by active ingredient name ("Acetaminophen") finds Paracetamol brand Dolo 500
    by_ing = await client.get("/api/v1/medicines?q=Acetaminophen")
    assert by_ing.status_code == 200
    assert by_ing.json()["total"] == 1
    assert by_ing.json()["items"][0]["id"] == seeded["para_id"]

    # Filter by dosage_form=CAPSULE & rx_required=true
    filtered = await client.get("/api/v1/medicines?dosage_form=CAPSULE&rx_required=true")
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["id"] == seeded["amox_id"]

    # Suggestions typeahead
    sugg = await client.get("/api/v1/medicines/suggestions?q=Amox")
    assert sugg.status_code == 200
    assert len(sugg.json()) == 1
    assert sugg.json()[0]["rx_required"] is True


async def test_cart_decimal_totals_and_otc_vs_rx_checkout(
    client: AsyncClient, seeded_admin_credentials: dict[str, str]
) -> None:
    admin_hdr = await _login_admin(client, seeded_admin_credentials)
    seeded = await _seed_sample_medicines(client, admin_hdr)
    cust_hdr, addr_id = await _register_customer_with_address(
        client, email="buyer2@medibridge.app", phone="+919811111102"
    )

    # Add 2 x Paracetamol (20.00 each -> 40.00 subtotal + 30.00 delivery = 70.00)
    add1 = await client.post(
        "/api/v1/cart/items",
        headers=cust_hdr,
        json={"medicine_id": seeded["para_id"], "quantity": 2},
    )
    assert add1.status_code == 201
    cart = add1.json()
    assert cart["subtotal_amount"] == "40.00"
    assert cart["delivery_fee"] == "30.00"
    assert cart["total_amount"] == "70.00"
    assert cart["requires_prescription"] is False

    # Checkout OTC order -> PENDING_REVIEW, cart cleared
    otc_order_res = await client.post(
        "/api/v1/orders/checkout",
        headers=cust_hdr,
        json={
            "delivery_address_id": addr_id,
            "handover_mode": "DOORSTEP",
            "payment_method": "COD",
        },
    )
    assert otc_order_res.status_code == 201, otc_order_res.text
    otc_order = otc_order_res.json()
    assert otc_order["status"] == "PENDING_REVIEW"
    assert otc_order["requires_prescription"] is False
    assert otc_order["total_amount"] == "70.00"

    empty_cart = (await client.get("/api/v1/cart", headers=cust_hdr)).json()
    assert empty_cart["items"] == []

    # Add 3 x Amoxicillin (120.00 each -> 360.00 >= 299.00 free delivery!)
    add_rx = await client.post(
        "/api/v1/cart/items",
        headers=cust_hdr,
        json={"medicine_id": seeded["amox_id"], "quantity": 3},
    )
    assert add_rx.status_code == 201
    assert add_rx.json()["delivery_fee"] == "0.00"
    assert add_rx.json()["requires_prescription"] is True

    # Meet-at-location requires coordinates
    missing_coords = await client.post(
        "/api/v1/orders/checkout",
        headers=cust_hdr,
        json={
            "delivery_address_id": addr_id,
            "handover_mode": "MEET_AT_LOCATION",
            "payment_method": "SIMULATED",
        },
    )
    assert missing_coords.status_code == 422

    # Valid meet-at-location Rx checkout -> AWAITING_PHARMACIST
    rx_order_res = await client.post(
        "/api/v1/orders/checkout",
        headers=cust_hdr,
        json={
            "delivery_address_id": addr_id,
            "handover_mode": "MEET_AT_LOCATION",
            "meet_latitude": "12.975000",
            "meet_longitude": "77.605000",
            "meet_landmark": "Metro Station Gate 2",
            "payment_method": "SIMULATED",
        },
    )
    assert rx_order_res.status_code == 201
    rx_order = rx_order_res.json()
    assert rx_order["status"] == "AWAITING_PHARMACIST"
    assert rx_order["requires_prescription"] is True

    # Admin CANNOT bypass Rx approval on Rx orders
    bypass_try = await client.post(
        f"/api/v1/admin/orders/{rx_order['id']}/review",
        headers=admin_hdr,
        json={"decision": "APPROVED"},
    )
    assert bypass_try.status_code == 409

    # Admin CAN approve OTC order
    approve_otc = await client.post(
        f"/api/v1/admin/orders/{otc_order['id']}/review",
        headers=admin_hdr,
        json={"decision": "APPROVED", "remarks": "OTC verified"},
    )
    assert approve_otc.status_code == 200
    assert approve_otc.json()["status"] == "APPROVED"


async def test_order_isolation_cancellation_and_state_machine(
    client: AsyncClient, seeded_admin_credentials: dict[str, str]
) -> None:
    admin_hdr = await _login_admin(client, seeded_admin_credentials)
    seeded = await _seed_sample_medicines(client, admin_hdr)
    cust1_hdr, addr1_id = await _register_customer_with_address(
        client, email="c1@medibridge.app", phone="+919811111103"
    )
    cust2_hdr, _ = await _register_customer_with_address(
        client, email="c2@medibridge.app", phone="+919811111104"
    )

    await client.post(
        "/api/v1/cart/items",
        headers=cust1_hdr,
        json={"medicine_id": seeded["para_id"], "quantity": 1},
    )
    order = (
        await client.post(
            "/api/v1/orders/checkout",
            headers=cust1_hdr,
            json={"delivery_address_id": addr1_id, "payment_method": "COD"},
        )
    ).json()

    # Customer 2 cannot inspect or cancel Customer 1's order
    assert (await client.get(f"/api/v1/orders/{order['id']}", headers=cust2_hdr)).status_code == 403
    assert (
        await client.post(
            f"/api/v1/orders/{order['id']}/cancel",
            headers=cust2_hdr,
            json={"reason": "Malicious cancel"},
        )
    ).status_code == 403

    # Customer 1 cancels cleanly
    cancel_res = await client.post(
        f"/api/v1/orders/{order['id']}/cancel",
        headers=cust1_hdr,
        json={"reason": "Ordered wrong strength"},
    )
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "CANCELLED"

    # Second cancel fails with 409 Invalid State Transition
    dup_cancel = await client.post(
        f"/api/v1/orders/{order['id']}/cancel",
        headers=cust1_hdr,
        json={"reason": "Retry cancel"},
    )
    assert dup_cancel.status_code == 409


async def test_testing_mode_rx_waiver_policy_lifecycle(
    client: AsyncClient, seeded_admin_credentials: dict[str, str]
) -> None:
    admin_hdr = await _login_admin(client, seeded_admin_credentials)
    seeded = await _seed_sample_medicines(client, admin_hdr)
    cust_hdr, addr_id = await _register_customer_with_address(
        client, email="rxwaiver@medibridge.app", phone="+919811111199"
    )

    # Default policy keeps strict Rx enforcement
    pol0 = await client.get("/api/v1/orders/policy", headers=cust_hdr)
    assert pol0.status_code == 200
    assert pol0.json()["allow_orders_without_prescription"] is False

    # Customer cannot change platform order policy (403 RBAC)
    forbid = await client.patch(
        "/api/v1/admin/settings/order-policy",
        headers=cust_hdr,
        json={"allow_orders_without_prescription": True},
    )
    assert forbid.status_code == 403

    # Admin enables testing-phase waiver in non-production
    enable_res = await client.patch(
        "/api/v1/admin/settings/order-policy",
        headers=admin_hdr,
        json={"allow_orders_without_prescription": True},
    )
    assert enable_res.status_code == 200
    assert enable_res.json()["allow_orders_without_prescription"] is True

    # Customer orders Rx medicine WITHOUT attaching any prescription -> PENDING_REVIEW
    await client.post(
        "/api/v1/cart/items",
        headers=cust_hdr,
        json={"medicine_id": seeded["amox_id"], "quantity": 1},
    )
    rx_no_doc = await client.post(
        "/api/v1/orders/checkout",
        headers=cust_hdr,
        json={
            "delivery_address_id": addr_id,
            "handover_mode": "DOORSTEP",
            "payment_method": "COD",
        },
    )
    assert rx_no_doc.status_code == 201, rx_no_doc.text
    order_id = rx_no_doc.json()["id"]
    assert rx_no_doc.json()["status"] == "PENDING_REVIEW"
    assert rx_no_doc.json()["requires_prescription"] is True
    assert rx_no_doc.json()["prescription_id"] is None

    # Admin approves cleanly without 409 conflict while testing waiver is active
    approve_res = await client.post(
        f"/api/v1/admin/orders/{order_id}/review",
        headers=admin_hdr,
        json={"decision": "APPROVED", "remarks": "Approved under testing waiver"},
    )
    assert approve_res.status_code == 200, approve_res.text
    assert approve_res.json()["status"] == "APPROVED"

    # Admin disables waiver -> strict enforcement restores immediately
    disable_res = await client.patch(
        "/api/v1/admin/settings/order-policy",
        headers=admin_hdr,
        json={"allow_orders_without_prescription": False},
    )
    assert disable_res.status_code == 200
    assert disable_res.json()["allow_orders_without_prescription"] is False

    await client.post(
        "/api/v1/cart/items",
        headers=cust_hdr,
        json={"medicine_id": seeded["amox_id"], "quantity": 1},
    )
    strict_res = await client.post(
        "/api/v1/orders/checkout",
        headers=cust_hdr,
        json={"delivery_address_id": addr_id, "payment_method": "COD"},
    )
    assert strict_res.status_code == 201
    assert strict_res.json()["status"] == "AWAITING_PHARMACIST"
    strict_approve = await client.post(
        f"/api/v1/admin/orders/{strict_res.json()['id']}/review",
        headers=admin_hdr,
        json={"decision": "APPROVED"},
    )
    assert strict_approve.status_code == 409


async def test_admin_medicine_image_upload_and_serve(
    client: AsyncClient, seeded_admin_credentials: dict[str, str]
) -> None:
    admin_hdr = await _login_admin(client, seeded_admin_credentials)
    cust_hdr, _ = await _register_customer_with_address(
        client, email="imgcust@medibridge.app", phone="+919811111200"
    )

    png_bytes = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc`\x00\x00"
        b"\x00\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82"
    )

    # Customer cannot upload medicine photos (403 RBAC)
    cust_try = await client.post(
        "/api/v1/admin/medicines/upload-image",
        headers=cust_hdr,
        files={"file": ("tablet.png", png_bytes, "image/png")},
    )
    assert cust_try.status_code == 403

    # Non-image payload rejected cleanly (415)
    bad_try = await client.post(
        "/api/v1/admin/medicines/upload-image",
        headers=admin_hdr,
        files={"file": ("evil.txt", b"not-an-image", "text/plain")},
    )
    assert bad_try.status_code == 415

    # Valid PNG photo uploaded and served cleanly
    up = await client.post(
        "/api/v1/admin/medicines/upload-image",
        headers=admin_hdr,
        files={"file": ("tablet.png", png_bytes, "image/png")},
    )
    assert up.status_code == 201, up.text
    img_url = up.json()["image_url"]
    assert img_url.startswith("/api/v1/medicines/images/")

    served = await client.get(img_url)
    assert served.status_code == 200
    assert served.headers["content-type"] == "image/png"
    assert served.content == png_bytes
