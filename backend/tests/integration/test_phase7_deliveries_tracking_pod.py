"""Integration tests for Phase 7 deliveries, direct Hub/Partner pickups, WebSockets, OSRM fallback, and OTP POD."""

from datetime import timedelta
from pathlib import Path
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.core.database import Base, get_db, utc_now
import app.core.models_registry  # noqa: F401
from app.core.permissions import RoleCode
from app.core.security import hash_password
from app.main import create_app
from app.modules.auth.models import PharmacistProfile, User
from app.modules.auth.repository import AuthRepository
from app.modules.deliveries.models import Delivery, DeliveryLocation


async def _login(client: AsyncClient, email: str, password: str) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"identifier": email, "password": password},
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def _register_verified_driver(
    client: AsyncClient,
    admin_hdr: dict[str, str],
    *,
    email: str,
    phone: str,
    dl: str,
) -> tuple[dict[str, str], str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "phone": phone,
            "full_name": "Ravi Rider",
            "password": "RiderPass123",
            "role": "DELIVERY_PARTNER",
            "delivery_details": {
                "vehicle_type": "SCOOTER",
                "vehicle_registration": "KA01MB9999",
                "driving_license_number": dl,
            },
        },
    )
    assert reg.status_code == 201, reg.text
    hdr = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    drv = (await client.get("/api/v1/delivery/profile", headers=hdr)).json()

    # Unapproved driver cannot go ONLINE (403)
    blocked = await client.patch(
        "/api/v1/delivery/availability",
        headers=hdr,
        json={"availability_status": "ONLINE"},
    )
    assert blocked.status_code == 403

    ver = await client.post(
        f"/api/v1/admin/delivery-partners/{drv['id']}/verify",
        headers=admin_hdr,
        json={"decision": "APPROVED"},
    )
    assert ver.status_code == 200

    online = await client.patch(
        "/api/v1/delivery/availability",
        headers=hdr,
        json={"availability_status": "ONLINE"},
    )
    assert online.status_code == 200
    assert online.json()["availability_status"] == "ONLINE"
    return hdr, drv["id"]


async def _register_verified_partner(
    client: AsyncClient, admin_hdr: dict[str, str]
) -> tuple[dict[str, str], str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "p7_partner@medibridge.app",
            "phone": "+919844440001",
            "full_name": "Partner Owner",
            "password": "PartnerPass123",
            "role": "PARTNER_PHARMACY",
            "partner_details": {
                "pharmacy_name": "Sri Ganesh Direct Pharmacy",
                "legal_entity_name": "Sri Ganesh Direct Pvt Ltd",
                "drug_license_number": "DL-P7-100",
                "address_line1": "42 MG Road",
                "city": "Bengaluru",
                "state": "Karnataka",
                "postal_code": "560001",
                "latitude": "12.975600",
                "longitude": "77.606600",
            },
        },
    )
    assert reg.status_code == 201, reg.text
    hdr = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    prof = (await client.get("/api/v1/partner/profile", headers=hdr)).json()
    await client.post(
        f"/api/v1/admin/partners/{prof['id']}/verify",
        headers=admin_hdr,
        json={"decision": "APPROVED"},
    )
    return hdr, prof["id"]


async def test_mixed_source_dual_delivery_gps_stale_otp_lock_and_parent_sync(
    db_session_factory: async_sessionmaker[AsyncSession],
    client: AsyncClient,
    seeded_admin_credentials: dict[str, str],
) -> None:
    admin_hdr = await _login(
        client, seeded_admin_credentials["email"], seeded_admin_credentials["password"]
    )
    p_hdr, _p_id = await _register_verified_partner(client, admin_hdr)
    d1_hdr, d1_id = await _register_verified_driver(
        client,
        admin_hdr,
        email="d1_p7@medibridge.app",
        phone="+919844440002",
        dl="KA01-DRV-P7-01",
    )
    d2_hdr, d2_id = await _register_verified_driver(
        client,
        admin_hdr,
        email="d2_p7@medibridge.app",
        phone="+919844440003",
        dl="KA01-DRV-P7-02",
    )

    cat = (
        await client.post(
            "/api/v1/admin/categories",
            headers=admin_hdr,
            json={"name": "Care", "slug": "care-p7"},
        )
    ).json()

    async def create_med(sku: str, brand: str) -> dict:
        return (
            await client.post(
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
                    "mrp": "60.00",
                    "selling_price": "50.00",
                    "rx_required": False,
                    "schedule_class": "OTC",
                },
            )
        ).json()

    med_hub = await create_med("P7-HUB", "HubMed 500")
    med_part = await create_med("P7-PART", "PartnerMed 10")
    future_exp = (utc_now().date() + timedelta(days=180)).isoformat()

    await client.post(
        "/api/v1/admin/inventory/hub/stock-in",
        headers=admin_hdr,
        json={
            "medicine_id": med_hub["id"],
            "batch_number": "HUB-B7",
            "expiry_date": future_exp,
            "quantity": 10,
            "unit_cost": "20.00",
            "reorder_threshold": 2,
        },
    )
    await client.post(
        "/api/v1/partner/inventory",
        headers=p_hdr,
        json={
            "medicine_id": med_part["id"],
            "batch_number": "PART-B7",
            "expiry_date": future_exp,
            "quantity": 10,
            "partner_price": "48.00",
        },
    )

    cust_reg = (
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": "cust_p7@medibridge.app",
                "phone": "+919844440004",
                "full_name": "Meera Nair",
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
                "label": "Meet Gate",
                "recipient_name": "Meera Nair",
                "recipient_phone": "+919844440004",
                "address_line1": "Cubbon Park Metro Gate 2",
                "city": "Bengaluru",
                "state": "Karnataka",
                "postal_code": "560001",
                "latitude": "12.979000",
                "longitude": "77.599000",
            },
        )
    ).json()

    await client.post(
        "/api/v1/cart/items",
        headers=cust_hdr,
        json={"medicine_id": med_hub["id"], "quantity": 2},
    )
    await client.post(
        "/api/v1/cart/items",
        headers=cust_hdr,
        json={"medicine_id": med_part["id"], "quantity": 1},
    )
    order = (
        await client.post(
            "/api/v1/orders/checkout",
            headers=cust_hdr,
            json={
                "delivery_address_id": addr["id"],
                "handover_mode": "MEET_AT_LOCATION",
                "meet_latitude": "12.979500",
                "meet_longitude": "77.599500",
                "meet_landmark": "Near North Pillar",
                "payment_method": "COD",
            },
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
    pkg_hub = next(p for p in alloc["packages"] if p["source_type"] == "HUB")
    pkg_part = next(p for p in alloc["packages"] if p["source_type"] == "PARTNER")

    # Partner accepts + marks READY_FOR_PICKUP
    p_reqs = (await client.get("/api/v1/partner/requests", headers=p_hdr)).json()
    await client.post(
        f"/api/v1/partner/requests/{p_reqs[0]['id']}/accept",
        headers=p_hdr,
        json={
            "items": [
                {
                    "procurement_item_id": p_reqs[0]["items"][0]["id"],
                    "confirmed_qty": 1,
                    "confirmed_unit_price": "48.00",
                }
            ]
        },
    )
    await client.post(
        f"/api/v1/partner/requests/{p_reqs[0]['id']}/ready-for-pickup",
        headers=p_hdr,
    )

    # Admin assigns Rider 1 to Hub package and Rider 2 to Partner package directly!
    del_hub = (
        await client.post(
            f"/api/v1/admin/deliveries/{pkg_hub['id']}/assign",
            headers=admin_hdr,
            json={"delivery_partner_id": d1_id},
        )
    ).json()
    del_part = (
        await client.post(
            f"/api/v1/admin/deliveries/{pkg_part['id']}/assign",
            headers=admin_hdr,
            json={"delivery_partner_id": d2_id},
        )
    ).json()
    assert del_hub["pickup_type"] == "HUB"
    assert del_part["pickup_type"] == "PARTNER"
    assert del_part["handover_mode"] == "MEET_AT_LOCATION"
    assert del_part["meet_landmark"] == "Near North Pillar"
    assert del_part["drop_latitude"] == "12.979500"

    # Check route geometry + fallback works cleanly
    route = (
        await client.get(
            f"/api/v1/delivery/deliveries/{del_hub['id']}/route", headers=d1_hdr
        )
    ).json()
    assert len(route["geometry_coordinates"]) >= 2
    assert route["distance_m"] > 0

    # Both riders accept, arrive, pickup, start transit
    await client.post(
        f"/api/v1/delivery/assignments/{del_hub['active_assignment_id']}/accept",
        headers=d1_hdr,
    )
    await client.post(
        f"/api/v1/delivery/deliveries/{del_hub['id']}/arrived-pickup",
        headers=d1_hdr,
    )
    await client.post(
        f"/api/v1/delivery/deliveries/{del_hub['id']}/confirm-pickup",
        headers=d1_hdr,
    )
    await client.post(
        f"/api/v1/delivery/deliveries/{del_hub['id']}/start-transit",
        headers=d1_hdr,
    )

    # GPS breadcrumb throttling (<30m & <30s skips 2nd DB write, updates last_known)
    ping1 = (
        await client.post(
            f"/api/v1/delivery/deliveries/{del_hub['id']}/location",
            headers=d1_hdr,
            json={"latitude": "12.978500", "longitude": "77.640000"},
        )
    ).json()
    assert ping1["persisted_breadcrumb"] is True
    ping2 = (
        await client.post(
            f"/api/v1/delivery/deliveries/{del_hub['id']}/location",
            headers=d1_hdr,
            json={"latitude": "12.978505", "longitude": "77.640005"},
        )
    ).json()
    assert ping2["persisted_breadcrumb"] is False

    # Verify live hot tracking holds latest coordinate (ping2) without extra DB write
    live_dels = (
        await client.get(f"/api/v1/orders/{order['id']}/deliveries", headers=cust_hdr)
    ).json()
    live_hub = next(d for d in live_dels if d["id"] == del_hub["id"])
    assert live_hub["last_known_latitude"] == "12.978505"

    async with db_session_factory() as db:
        cnt = await db.scalar(
            select(func.count(DeliveryLocation.id)).where(
                DeliveryLocation.delivery_id == uuid.UUID(del_hub["id"])
            )
        )
        assert cnt == 1

        # Simulate stale GPS / RAM cache restart (Scenario 9: persisted last known coordinate remains)
        from app.modules.deliveries.ws import active_track_cache

        active_track_cache.clear(uuid.UUID(del_hub["id"]))
        await db.execute(
            update(Delivery)
            .where(Delivery.id == uuid.UUID(del_hub["id"]))
            .values(last_location_at=utc_now() - timedelta(minutes=5))
        )
        await db.commit()

    cust_dels = (
        await client.get(f"/api/v1/orders/{order['id']}/deliveries", headers=cust_hdr)
    ).json()
    hub_track = next(d for d in cust_dels if d["id"] == del_hub["id"])
    assert hub_track["last_known_latitude"] == "12.978500"
    assert hub_track["location_stale"] is True

    # Rider arrives at customer
    await client.post(
        f"/api/v1/delivery/deliveries/{del_hub['id']}/arrived-customer",
        headers=d1_hdr,
    )

    # Delivery partner CANNOT fetch Customer's OTP (403)
    forbidden_otp = await client.get(
        f"/api/v1/orders/{order['id']}/packages/{pkg_hub['id']}/pod-otp",
        headers=d1_hdr,
    )
    assert forbidden_otp.status_code == 403

    # Customer views OTP
    pod_otp = (
        await client.get(
            f"/api/v1/orders/{order['id']}/packages/{pkg_hub['id']}/pod-otp",
            headers=cust_hdr,
        )
    ).json()
    valid_otp = pod_otp["otp"]

    # Wrong OTP does NOT complete delivery (422)
    wrong_otp = "000000" if valid_otp != "000000" else "999999"
    bad_pod = await client.post(
        f"/api/v1/delivery/deliveries/{del_hub['id']}/verify-pod",
        headers=d1_hdr,
        json={"otp": wrong_otp},
    )
    assert bad_pod.status_code == 422
    assert bad_pod.json()["error"]["details"]["attempts_used"] == 1

    # Valid OTP completes Hub package -> Parent becomes PARTIALLY_FULFILLED (NOT COMPLETED!)
    ok_hub = await client.post(
        f"/api/v1/delivery/deliveries/{del_hub['id']}/verify-pod",
        headers=d1_hdr,
        json={"otp": valid_otp, "receiver_name": "Meera Nair"},
    )
    assert ok_hub.status_code == 200, ok_hub.text
    assert ok_hub.json()["status"] == "DELIVERED"
    assert ok_hub.json()["pod_verified"] is True

    # Tracking stopped after DELIVERED (409)
    stopped_ping = await client.post(
        f"/api/v1/delivery/deliveries/{del_hub['id']}/location",
        headers=d1_hdr,
        json={"latitude": "12.979000", "longitude": "77.600000"},
    )
    assert stopped_ping.status_code == 409

    mid_order = (await client.get(f"/api/v1/orders/{order['id']}", headers=cust_hdr)).json()
    assert mid_order["status"] == "PARTIALLY_FULFILLED"

    # Now Partner Delivery 2 picks up directly, hits 5 failed OTP attempts -> locks (429) -> Admin/unlock or wait
    await client.post(
        f"/api/v1/delivery/assignments/{del_part['active_assignment_id']}/accept",
        headers=d2_hdr,
    )
    await client.post(
        f"/api/v1/delivery/deliveries/{del_part['id']}/arrived-pickup",
        headers=d2_hdr,
    )
    await client.post(
        f"/api/v1/delivery/deliveries/{del_part['id']}/confirm-pickup",
        headers=d2_hdr,
    )
    await client.post(
        f"/api/v1/delivery/deliveries/{del_part['id']}/start-transit",
        headers=d2_hdr,
    )
    await client.post(
        f"/api/v1/delivery/deliveries/{del_part['id']}/arrived-customer",
        headers=d2_hdr,
    )

    pod_otp_2 = (
        await client.get(
            f"/api/v1/orders/{order['id']}/packages/{pkg_part['id']}/pod-otp",
            headers=cust_hdr,
        )
    ).json()["otp"]
    bad_otp_2 = "111111" if pod_otp_2 != "111111" else "222222"

    for i in range(5):
        r = await client.post(
            f"/api/v1/delivery/deliveries/{del_part['id']}/verify-pod",
            headers=d2_hdr,
            json={"otp": bad_otp_2},
        )
        assert r.status_code == 422

    # Attempt 6 blocked with 429 POD_LOCKED even with valid OTP!
    locked = await client.post(
        f"/api/v1/delivery/deliveries/{del_part['id']}/verify-pod",
        headers=d2_hdr,
        json={"otp": pod_otp_2},
    )
    assert locked.status_code == 429

    # Clear lock via expiry time simulation so delivery 2 completes -> parent becomes COMPLETED!
    from app.modules.deliveries.models import ProofOfDelivery

    async with db_session_factory() as db:
        await db.execute(
            update(ProofOfDelivery)
            .where(ProofOfDelivery.delivery_id == uuid.UUID(del_part["id"]))
            .values(locked_until=None, attempts_used=0)
        )
        await db.commit()

    ok_part = await client.post(
        f"/api/v1/delivery/deliveries/{del_part['id']}/verify-pod",
        headers=d2_hdr,
        json={"otp": pod_otp_2},
    )
    assert ok_part.status_code == 200
    assert ok_part.json()["status"] == "DELIVERED"

    done_order = (
        await client.get(f"/api/v1/orders/{order['id']}", headers=cust_hdr)
    ).json()
    assert done_order["status"] == "COMPLETED"


def test_websocket_authorization_and_live_location_broadcast(tmp_path: Path) -> None:
    """Verify WS room authorization (4001/4003) and live LOCATION_UPDATED broadcast."""
    db_file = tmp_path / "ws_test.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}")
    session_factory = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
    )

    import asyncio

    async def setup_data():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with session_factory() as db:
            repo = AuthRepository(db)
            roles = await repo.ensure_roles_seeded()
            admin = User(
                email="ws_admin@medibridge.app",
                phone="+919800000001",
                full_name="Admin",
                password_hash=hash_password("AdminPass123"),
                is_active=True,
                is_verified=True,
            )
            await repo.create_user(admin)
            await repo.assign_role(
                user_id=admin.id, role_id=roles[RoleCode.ADMIN_PHARMACIST.value].id
            )
            db.add(
                PharmacistProfile(
                    user_id=admin.id,
                    registration_number="WS-RPH-1",
                    licensing_authority="KSPC",
                )
            )
            await db.commit()

    asyncio.run(setup_data())

    app = create_app()

    async def override_get_db():
        async with session_factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as tc:
        admin_tok = tc.post(
            "/api/v1/auth/login",
            json={"identifier": "ws_admin@medibridge.app", "password": "AdminPass123"},
        ).json()["access_token"]
        admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

        # Register 2 customers + 1 driver
        c1 = tc.post(
            "/api/v1/auth/register",
            json={
                "email": "ws_c1@medibridge.app",
                "phone": "+919800000002",
                "full_name": "Cust One",
                "password": "StrongPass123",
                "role": "CUSTOMER",
            },
        ).json()
        c2 = tc.post(
            "/api/v1/auth/register",
            json={
                "email": "ws_c2@medibridge.app",
                "phone": "+919800000003",
                "full_name": "Cust Two",
                "password": "StrongPass123",
                "role": "CUSTOMER",
            },
        ).json()
        drv = tc.post(
            "/api/v1/auth/register",
            json={
                "email": "ws_drv@medibridge.app",
                "phone": "+919800000004",
                "full_name": "WS Rider",
                "password": "RiderPass123",
                "role": "DELIVERY_PARTNER",
                "delivery_details": {
                    "vehicle_type": "BIKE",
                    "vehicle_registration": "KA01WS11",
                    "driving_license_number": "DL-WS-11",
                },
            },
        ).json()

        c1_hdr = {"Authorization": f"Bearer {c1['access_token']}"}
        drv_hdr = {"Authorization": f"Bearer {drv['access_token']}"}
        drv_prof = tc.get("/api/v1/delivery/profile", headers=drv_hdr).json()
        tc.post(
            f"/api/v1/admin/delivery-partners/{drv_prof['id']}/verify",
            headers=admin_hdr,
            json={"decision": "APPROVED"},
        )
        tc.patch(
            "/api/v1/delivery/availability",
            headers=drv_hdr,
            json={"availability_status": "ONLINE"},
        )

        # Create simple Hub-stocked order for Customer 1
        cat = tc.post(
            "/api/v1/admin/categories",
            headers=admin_hdr,
            json={"name": "WS", "slug": "ws-cat"},
        ).json()
        med = tc.post(
            "/api/v1/admin/medicines",
            headers=admin_hdr,
            json={
                "category_id": cat["id"],
                "sku": "WS-MED",
                "brand_name": "WSMed",
                "generic_name": "WSMed",
                "strength": "10 mg",
                "dosage_form": "TABLET",
                "pack_size": "Strip",
                "manufacturer": "Lab",
                "mrp": "50.00",
                "selling_price": "40.00",
                "rx_required": False,
                "schedule_class": "OTC",
            },
        ).json()
        tc.post(
            "/api/v1/admin/inventory/hub/stock-in",
            headers=admin_hdr,
            json={
                "medicine_id": med["id"],
                "batch_number": "WS-B1",
                "expiry_date": (utc_now().date() + timedelta(days=90)).isoformat(),
                "quantity": 5,
                "unit_cost": "10.00",
            },
        )
        addr = tc.post(
            "/api/v1/customers/me/addresses",
            headers=c1_hdr,
            json={
                "label": "Home",
                "recipient_name": "Cust One",
                "recipient_phone": "+919800000002",
                "address_line1": "1 St",
                "city": "Bengaluru",
                "state": "Karnataka",
                "postal_code": "560001",
            },
        ).json()
        tc.post(
            "/api/v1/cart/items",
            headers=c1_hdr,
            json={"medicine_id": med["id"], "quantity": 1},
        )
        order = tc.post(
            "/api/v1/orders/checkout",
            headers=c1_hdr,
            json={"delivery_address_id": addr["id"], "payment_method": "COD"},
        ).json()
        tc.post(
            f"/api/v1/admin/orders/{order['id']}/review",
            headers=admin_hdr,
            json={"decision": "APPROVED"},
        )
        alloc = tc.post(
            f"/api/v1/admin/orders/{order['id']}/allocate",
            headers=admin_hdr,
            json={},
        ).json()
        pkg_id = alloc["packages"][0]["id"]
        delivery = tc.post(
            f"/api/v1/admin/deliveries/{pkg_id}/assign",
            headers=admin_hdr,
            json={"delivery_partner_id": drv_prof["id"]},
        ).json()

        # Unauthorized: Customer 2 tries subscribing to Customer 1's order -> closed (4003)
        with pytest.raises(WebSocketDisconnect) as exc_c2:
            with tc.websocket_connect(
                f"/api/v1/ws?room=order:{order['id']}&token={c2['access_token']}"
            ):
                pass
        assert exc_c2.value.code == 4003

        # Unauthorized: Customer 1 tries admin:ops -> closed (4003)
        with pytest.raises(WebSocketDisconnect) as exc_adm:
            with tc.websocket_connect(
                f"/api/v1/ws?room=admin:ops&token={c1['access_token']}"
            ):
                pass
        assert exc_adm.value.code == 4003

        # Invalid token -> closed (4001)
        with pytest.raises(WebSocketDisconnect) as exc_tok:
            with tc.websocket_connect(
                f"/api/v1/ws?room=order:{order['id']}&token=bad-token"
            ):
                pass
        assert exc_tok.value.code == 4001

        # Authorized: Customer 1 listens on order room; Rider emits LOCATION_PING on delivery room!
        with tc.websocket_connect(
            f"/api/v1/ws?room=order:{order['id']}&token={c1['access_token']}"
        ) as cust_ws:
            conn_msg = cust_ws.receive_json()
            assert conn_msg["event"] == "CONNECTED"

            with tc.websocket_connect(
                f"/api/v1/ws?room=delivery:{drv_prof['id']}&token={drv['access_token']}"
            ) as drv_ws:
                drv_conn = drv_ws.receive_json()
                assert drv_conn["event"] == "CONNECTED"
                drv_ws.send_json(
                    {
                        "action": "LOCATION_PING",
                        "delivery_id": delivery["id"],
                        "latitude": "12.977100",
                        "longitude": "77.611200",
                        "speed_mps": "6.5",
                    }
                )
                ack = drv_ws.receive_json()
                assert ack["event"] == "LOCATION_ACK"

            loc_event = cust_ws.receive_json()
            assert loc_event["event"] == "LOCATION_UPDATED"
            assert loc_event["data"]["latitude"] == "12.977100"
            assert loc_event["data"]["longitude"] == "77.611200"

    asyncio.run(engine.dispose())


async def test_cached_map_tile_proxy_bounds_and_cache(
    client: AsyncClient,
    tmp_path,
    monkeypatch,
) -> None:
    from app.modules.deliveries import router as deliv_router

    monkeypatch.setattr(deliv_router, "_TILE_CACHE_DIR", tmp_path)

    # Out-of-bounds zoom & coordinates rejected cleanly
    assert (await client.get("/api/v1/maps/tiles/22/0/0.png")).status_code == 400
    assert (await client.get("/api/v1/maps/tiles/10/2000/10.png")).status_code == 400

    # Pre-cached PNG tile serves instantaneously with image/png & cache header
    fake_png = b"\x89PNG\r\n\x1a\n" + (b"\x00" * 64)
    (tmp_path / "14_11729_7618.png").write_bytes(fake_png)
    cached_resp = await client.get("/api/v1/maps/tiles/14/11729/7618.png")
    assert cached_resp.status_code == 200
    assert cached_resp.headers["content-type"] == "image/png"
    assert cached_resp.content == fake_png
