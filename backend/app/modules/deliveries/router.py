"""FastAPI endpoints for Phase 7 deliveries, dispatch, OSRM routing, tracking, and OTP POD."""

from pathlib import Path
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.permissions import CurrentPrincipal, RoleCode, require_roles
from app.modules.deliveries.schemas import (
    AdminAssignDeliveryRequest,
    DeliveryAssignmentRejectRequest,
    DeliveryAvailabilityUpdate,
    DeliveryDashboardOut,
    DeliveryFailRequest,
    DeliveryPartnerOut,
    DeliveryRouteOut,
    DeliverySummaryOut,
    DeliveryVerificationAction,
    LocationPingRequest,
    LocationPingResultOut,
    PodOtpOut,
    VerifyPodRequest,
)
from app.modules.deliveries.service import DeliveryService

router = APIRouter(tags=["deliveries"])

_TILE_CACHE_DIR = Path(get_settings().private_storage_dir).resolve().parent / "tile_cache"


@router.get("/maps/tiles/{z}/{x}/{y}.png")
async def get_cached_osm_tile(z: int, x: int, y: int) -> Response:
    """Serve cached OpenStreetMap raster tiles for in-app Expo Go map viewports."""
    if z < 0 or z > 19:
        raise HTTPException(status_code=400, detail="Zoom level out of bounds.")
    max_idx = (1 << z) - 1
    if x < 0 or x > max_idx or y < 0 or y > max_idx:
        raise HTTPException(status_code=400, detail="Tile coordinates out of bounds.")

    _TILE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_path = _TILE_CACHE_DIR / f"{z}_{x}_{y}.png"
    if cache_path.is_file():
        return Response(
            content=cache_path.read_bytes(),
            media_type="image/png",
            headers={"Cache-Control": "public, max-age=86400"},
        )

    candidates = [
        (
            f"https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
            {"User-Agent": "MediBridge-App/1.0"},
        ),
        (
            f"https://a.tile.openstreetmap.fr/hot/{z}/{x}/{y}.png",
            {"User-Agent": "MediBridge-App/1.0 (+https://medibridge.in)"},
        ),
        (
            f"https://tile.openstreetmap.org/{z}/{x}/{y}.png",
            {"User-Agent": "MediBridge-App/1.0 (+https://medibridge.in)"},
        ),
    ]
    async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
        for url, hdrs in candidates:
            try:
                resp = await client.get(url, headers=hdrs)
                min_bytes = 7500 if "tile.openstreetmap.org" in url else 256
                if resp.status_code == 200 and len(resp.content) > min_bytes:
                    cache_path.write_bytes(resp.content)
                    ctype = resp.headers.get("content-type") or "image/png"
                    return Response(
                        content=resp.content,
                        media_type=ctype,
                        headers={"Cache-Control": "public, max-age=86400"},
                    )
            except Exception:
                continue

    raise HTTPException(status_code=502, detail="Unable to load map tile upstream.")


@router.get("/delivery/profile", response_model=DeliveryPartnerOut)
async def get_delivery_profile(
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.DELIVERY_PARTNER)),
    db: AsyncSession = Depends(get_db),
) -> DeliveryPartnerOut:
    return await DeliveryService(db).get_profile(principal)


@router.get("/delivery/dashboard", response_model=DeliveryDashboardOut)
async def get_delivery_dashboard(
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.DELIVERY_PARTNER)),
    db: AsyncSession = Depends(get_db),
) -> DeliveryDashboardOut:
    return await DeliveryService(db).get_dashboard(principal)


@router.patch("/delivery/availability", response_model=DeliveryPartnerOut)
async def update_delivery_availability(
    payload: DeliveryAvailabilityUpdate,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.DELIVERY_PARTNER)),
    db: AsyncSession = Depends(get_db),
) -> DeliveryPartnerOut:
    return await DeliveryService(db).update_availability(principal, payload)


@router.get("/delivery/deliveries", response_model=list[DeliverySummaryOut])
async def list_my_deliveries(
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.DELIVERY_PARTNER)),
    db: AsyncSession = Depends(get_db),
) -> list[DeliverySummaryOut]:
    return await DeliveryService(db).list_driver_deliveries(principal)


@router.get("/delivery/deliveries/{delivery_id}", response_model=DeliverySummaryOut)
async def get_delivery_detail(
    delivery_id: uuid.UUID,
    principal: CurrentPrincipal = Depends(
        require_roles(
            RoleCode.DELIVERY_PARTNER, RoleCode.ADMIN_PHARMACIST, RoleCode.CUSTOMER
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> DeliverySummaryOut:
    return await DeliveryService(db).get_delivery_detail(principal, delivery_id)


@router.get("/delivery/deliveries/{delivery_id}/route", response_model=DeliveryRouteOut)
async def get_delivery_route(
    delivery_id: uuid.UUID,
    principal: CurrentPrincipal = Depends(
        require_roles(
            RoleCode.DELIVERY_PARTNER, RoleCode.ADMIN_PHARMACIST, RoleCode.CUSTOMER
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> DeliveryRouteOut:
    return await DeliveryService(db).get_delivery_route(principal, delivery_id)


@router.post(
    "/delivery/assignments/{assignment_id}/accept",
    response_model=DeliverySummaryOut,
)
async def accept_delivery_assignment(
    assignment_id: uuid.UUID,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.DELIVERY_PARTNER)),
    db: AsyncSession = Depends(get_db),
) -> DeliverySummaryOut:
    return await DeliveryService(db).respond_assignment(
        principal, assignment_id, accept=True
    )


@router.post(
    "/delivery/assignments/{assignment_id}/reject",
    response_model=DeliverySummaryOut,
)
async def reject_delivery_assignment(
    assignment_id: uuid.UUID,
    payload: DeliveryAssignmentRejectRequest,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.DELIVERY_PARTNER)),
    db: AsyncSession = Depends(get_db),
) -> DeliverySummaryOut:
    return await DeliveryService(db).respond_assignment(
        principal, assignment_id, accept=False, reason=payload.reason
    )


@router.post(
    "/delivery/deliveries/{delivery_id}/arrived-pickup",
    response_model=DeliverySummaryOut,
)
async def mark_arrived_pickup(
    delivery_id: uuid.UUID,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.DELIVERY_PARTNER)),
    db: AsyncSession = Depends(get_db),
) -> DeliverySummaryOut:
    return await DeliveryService(db).mark_arrived_pickup(principal, delivery_id)


@router.post(
    "/delivery/deliveries/{delivery_id}/confirm-pickup",
    response_model=DeliverySummaryOut,
)
async def confirm_delivery_pickup(
    delivery_id: uuid.UUID,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.DELIVERY_PARTNER)),
    db: AsyncSession = Depends(get_db),
) -> DeliverySummaryOut:
    return await DeliveryService(db).confirm_pickup(principal, delivery_id)


@router.post(
    "/delivery/deliveries/{delivery_id}/start-transit",
    response_model=DeliverySummaryOut,
)
async def start_delivery_transit(
    delivery_id: uuid.UUID,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.DELIVERY_PARTNER)),
    db: AsyncSession = Depends(get_db),
) -> DeliverySummaryOut:
    return await DeliveryService(db).start_transit(principal, delivery_id)


@router.post(
    "/delivery/deliveries/{delivery_id}/location",
    response_model=LocationPingResultOut,
)
async def post_delivery_location(
    delivery_id: uuid.UUID,
    payload: LocationPingRequest,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.DELIVERY_PARTNER)),
    db: AsyncSession = Depends(get_db),
) -> LocationPingResultOut:
    return await DeliveryService(db).record_location_ping(principal, delivery_id, payload)


@router.post(
    "/delivery/deliveries/{delivery_id}/arrived-customer",
    response_model=DeliverySummaryOut,
)
async def mark_arrived_customer(
    delivery_id: uuid.UUID,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.DELIVERY_PARTNER)),
    db: AsyncSession = Depends(get_db),
) -> DeliverySummaryOut:
    return await DeliveryService(db).mark_arrived_customer(principal, delivery_id)


@router.post(
    "/delivery/deliveries/{delivery_id}/verify-pod",
    response_model=DeliverySummaryOut,
)
async def verify_delivery_pod(
    delivery_id: uuid.UUID,
    payload: VerifyPodRequest,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.DELIVERY_PARTNER)),
    db: AsyncSession = Depends(get_db),
) -> DeliverySummaryOut:
    return await DeliveryService(db).verify_pod(principal, delivery_id, payload)


@router.post(
    "/delivery/deliveries/{delivery_id}/fail",
    response_model=DeliverySummaryOut,
)
async def fail_delivery(
    delivery_id: uuid.UUID,
    payload: DeliveryFailRequest,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.DELIVERY_PARTNER)),
    db: AsyncSession = Depends(get_db),
) -> DeliverySummaryOut:
    return await DeliveryService(db).fail_delivery(principal, delivery_id, payload)


@router.get("/orders/{order_id}/deliveries", response_model=list[DeliverySummaryOut])
async def list_order_deliveries(
    order_id: uuid.UUID,
    principal: CurrentPrincipal = Depends(
        require_roles(RoleCode.CUSTOMER, RoleCode.ADMIN_PHARMACIST)
    ),
    db: AsyncSession = Depends(get_db),
) -> list[DeliverySummaryOut]:
    return await DeliveryService(db).list_order_deliveries(principal, order_id)


@router.get(
    "/orders/{order_id}/packages/{fulfilment_id}/pod-otp",
    response_model=PodOtpOut,
)
async def get_package_pod_otp(
    order_id: uuid.UUID,
    fulfilment_id: uuid.UUID,
    principal: CurrentPrincipal = Depends(
        require_roles(RoleCode.CUSTOMER, RoleCode.ADMIN_PHARMACIST)
    ),
    db: AsyncSession = Depends(get_db),
) -> PodOtpOut:
    return await DeliveryService(db).get_customer_pod_otp(
        principal, order_id, fulfilment_id, regenerate=False
    )


@router.post(
    "/orders/{order_id}/packages/{fulfilment_id}/pod-otp/regenerate",
    response_model=PodOtpOut,
)
async def regenerate_package_pod_otp(
    order_id: uuid.UUID,
    fulfilment_id: uuid.UUID,
    principal: CurrentPrincipal = Depends(
        require_roles(RoleCode.CUSTOMER, RoleCode.ADMIN_PHARMACIST)
    ),
    db: AsyncSession = Depends(get_db),
) -> PodOtpOut:
    return await DeliveryService(db).get_customer_pod_otp(
        principal, order_id, fulfilment_id, regenerate=True
    )


@router.get("/admin/delivery-partners", response_model=list[DeliveryPartnerOut])
async def list_delivery_partners(
    verification_status: str | None = Query(default=None),
    _admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> list[DeliveryPartnerOut]:
    return await DeliveryService(db).list_drivers_for_admin(
        verification_status=verification_status
    )


@router.post(
    "/admin/delivery-partners/{driver_id}/verify",
    response_model=DeliveryPartnerOut,
)
async def verify_delivery_partner(
    driver_id: uuid.UUID,
    payload: DeliveryVerificationAction,
    admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> DeliveryPartnerOut:
    return await DeliveryService(db).verify_driver(admin, driver_id, payload)


@router.post(
    "/admin/deliveries/{fulfilment_id}/assign",
    response_model=DeliverySummaryOut,
    status_code=status.HTTP_201_CREATED,
)
async def assign_delivery_partner(
    fulfilment_id: uuid.UUID,
    payload: AdminAssignDeliveryRequest,
    admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> DeliverySummaryOut:
    return await DeliveryService(db).assign_delivery(admin, fulfilment_id, payload)


@router.get("/admin/deliveries", response_model=list[DeliverySummaryOut])
async def list_admin_deliveries(
    _admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> list[DeliverySummaryOut]:
    return await DeliveryService(db).list_admin_deliveries()
