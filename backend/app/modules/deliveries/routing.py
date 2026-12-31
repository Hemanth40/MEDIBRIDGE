"""Open-source OSRM routing adapter with deterministic road-factor GeoJSON fallback."""

from dataclasses import dataclass
import logging
import math

import httpx

from app.core.config import get_settings

logger = logging.getLogger("medibridge.routing")


@dataclass(slots=True)
class RouteGeometryResult:
    route_source: str
    distance_m: int
    duration_s: int
    coordinates: list[list[float]]  # [[lng, lat], ...]


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _fallback_route(
    pickup_lat: float,
    pickup_lng: float,
    drop_lat: float,
    drop_lng: float,
) -> RouteGeometryResult:
    """Compute road-factor distance/ETA and gently curved GeoJSON LineString."""
    direct_m = haversine_meters(pickup_lat, pickup_lng, drop_lat, drop_lng)
    road_m = max(150, int(round(direct_m * 1.28)))
    # ~24 km/h urban speed (6.67 m/s) + 120s handover/signal buffer
    duration_s = max(120, int(round(road_m / 6.67)) + 120)

    steps = 12
    coords: list[list[float]] = []
    dlat = drop_lat - pickup_lat
    dlng = drop_lng - pickup_lng
    for i in range(steps + 1):
        t = i / steps
        # Slight perpendicular road bend unless origin == destination
        bend = math.sin(t * math.pi) * 0.08
        lat = pickup_lat + dlat * t + (-dlng) * bend
        lng = pickup_lng + dlng * t + dlat * bend
        coords.append([round(lng, 6), round(lat, 6)])

    return RouteGeometryResult(
        route_source="estimated_fallback",
        distance_m=road_m,
        duration_s=duration_s,
        coordinates=coords,
    )


async def fetch_osrm_or_fallback_route(
    pickup_lat: float,
    pickup_lng: float,
    drop_lat: float,
    drop_lng: float,
) -> RouteGeometryResult:
    """Query configured self-hosted OSRM server; fall back cleanly if offline/unconfigured."""
    settings = get_settings()
    base = (settings.osrm_base_url or "").strip().rstrip("/")
    if base:
        url = (
            f"{base}/route/v1/driving/"
            f"{pickup_lng},{pickup_lat};{drop_lng},{drop_lat}"
            "?overview=full&geometries=geojson"
        )
        try:
            async with httpx.AsyncClient(timeout=2.5) as client:
                resp = await client.get(url)
            if resp.status_code == 200:
                body = resp.json()
                routes = body.get("routes") or []
                if routes and routes[0].get("geometry", {}).get("coordinates"):
                    r0 = routes[0]
                    return RouteGeometryResult(
                        route_source="osrm",
                        distance_m=int(round(float(r0.get("distance", 0)))),
                        duration_s=int(round(float(r0.get("duration", 0)))),
                        coordinates=[
                            [round(float(pt[0]), 6), round(float(pt[1]), 6)]
                            for pt in r0["geometry"]["coordinates"]
                        ],
                    )
            logger.warning("OSRM returned status %s; using road-factor fallback", resp.status_code)
        except Exception as exc:
            logger.warning("OSRM lookup failed (%s); using road-factor fallback", exc)

    return _fallback_route(pickup_lat, pickup_lng, drop_lat, drop_lng)
