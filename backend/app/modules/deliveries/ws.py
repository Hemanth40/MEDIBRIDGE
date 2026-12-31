"""FastAPI WebSocket room manager, JWT room authorization, and active GPS track cache."""

from collections import defaultdict
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
import logging
from typing import Any
import uuid

logger = logging.getLogger("medibridge.ws")

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db, utc_now
from app.core.exceptions import AuthenticationError, AuthorizationError
from app.core.permissions import CurrentPrincipal, RoleCode, resolve_principal_from_token
from app.modules.customers.models import CustomerProfile
from app.modules.deliveries.models import Delivery, DeliveryPartner
from app.modules.orders.models import Order
from app.modules.partners.models import PartnerPharmacy

ws_router = APIRouter(tags=["websocket"])


@dataclass(slots=True)
class ActiveTrackState:
    latitude: float
    longitude: float
    heading: float | None
    speed_mps: float | None
    accuracy_m: float | None
    recorded_at: datetime
    last_db_lat: float | None = None
    last_db_lng: float | None = None
    last_db_at: datetime | None = None


class ActiveTrackCache:
    """In-memory hot cache for live GPS telemetry so every tick does not hit Neon."""

    def __init__(self) -> None:
        self._tracks: dict[uuid.UUID, ActiveTrackState] = {}

    def get(self, delivery_id: uuid.UUID) -> ActiveTrackState | None:
        return self._tracks.get(delivery_id)

    def put(self, delivery_id: uuid.UUID, state: ActiveTrackState) -> None:
        self._tracks[delivery_id] = state

    def clear(self, delivery_id: uuid.UUID) -> None:
        self._tracks.pop(delivery_id, None)


class WebSocketHub:
    """Room-based WebSocket fanout manager."""

    def __init__(self) -> None:
        self._rooms: dict[str, set[WebSocket]] = defaultdict(set)

    async def subscribe(self, room: str, websocket: WebSocket) -> None:
        self._rooms[room].add(websocket)

    def unsubscribe_all(self, websocket: WebSocket) -> None:
        empty: list[str] = []
        for room, conns in self._rooms.items():
            conns.discard(websocket)
            if not conns:
                empty.append(room)
        for room in empty:
            self._rooms.pop(room, None)

    async def broadcast(
        self, room: str, event_type: str, data: dict[str, Any]
    ) -> None:
        conns = list(self._rooms.get(room, set()))
        if not conns:
            return
        frame = {
            "event": event_type,
            "room": room,
            "timestamp": utc_now().isoformat(),
            "data": data,
        }
        stale: list[WebSocket] = []
        for ws in conns:
            try:
                await ws.send_json(frame)
            except Exception as exc:
                logger.debug("Removing stale WebSocket subscriber from %s: %s", room, exc)
                stale.append(ws)
        for ws in stale:
            self.unsubscribe_all(ws)

    def subscriber_count(self, room: str) -> int:
        return len(self._rooms.get(room, set()))


active_track_cache = ActiveTrackCache()
ws_hub = WebSocketHub()


async def authenticate_ws_token(db: AsyncSession, token: str) -> CurrentPrincipal:
    return await resolve_principal_from_token(db, token)


async def authorize_ws_room(
    db: AsyncSession, principal: CurrentPrincipal, room: str
) -> bool:
    """Enforce strict room-level authorization before allowing subscription."""
    room = room.strip()
    if room == "admin:ops":
        return RoleCode.ADMIN_PHARMACIST in principal.roles

    if ":" not in room:
        return False
    prefix, raw_id = room.split(":", 1)
    try:
        target_id = uuid.UUID(raw_id)
    except ValueError:
        return False

    if RoleCode.ADMIN_PHARMACIST in principal.roles:
        return prefix in {"order", "partner", "delivery"}

    if prefix == "order":
        if RoleCode.CUSTOMER not in principal.roles:
            return False
        profile = (
            await db.execute(
                select(CustomerProfile).where(
                    CustomerProfile.user_id == principal.user_id
                )
            )
        ).scalar_one_or_none()
        if profile is None:
            return False
        order = (
            await db.execute(select(Order).where(Order.id == target_id))
        ).scalar_one_or_none()
        return order is not None and order.customer_id == profile.id

    if prefix == "partner":
        if RoleCode.PARTNER_PHARMACY not in principal.roles:
            return False
        partner = (
            await db.execute(
                select(PartnerPharmacy).where(
                    PartnerPharmacy.id == target_id,
                    PartnerPharmacy.owner_user_id == principal.user_id,
                )
            )
        ).scalar_one_or_none()
        return partner is not None

    if prefix == "delivery":
        if RoleCode.DELIVERY_PARTNER not in principal.roles:
            return False
        driver = (
            await db.execute(
                select(DeliveryPartner).where(
                    DeliveryPartner.id == target_id,
                    DeliveryPartner.user_id == principal.user_id,
                )
            )
        ).scalar_one_or_none()
        return driver is not None

    return False


@asynccontextmanager
async def _open_ws_db(websocket: WebSocket):
    """Resolve `get_db` (honoring FastAPI test overrides) for brief WS transactions."""
    provider = websocket.app.dependency_overrides.get(get_db, get_db)
    gen = provider()
    db = await anext(gen)
    try:
        yield db
    finally:
        try:
            await gen.aclose()
        except Exception:
            pass


@ws_router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    room: str = Query(..., min_length=3, max_length=80),
    token: str | None = Query(default=None),
) -> None:
    raw_token = token
    if not raw_token:
        auth_header = websocket.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            raw_token = auth_header.split(" ", 1)[1].strip()

    if not raw_token:
        await websocket.close(code=4001, reason="Missing authentication token")
        return

    async with _open_ws_db(websocket) as db:
        try:
            principal = await authenticate_ws_token(db, raw_token)
        except (AuthenticationError, AuthorizationError) as exc:
            await websocket.close(code=4001, reason=str(exc)[:100] or "Unauthorized")
            return

        allowed = await authorize_ws_room(db, principal, room)
        if not allowed:
            await websocket.close(code=4003, reason="Forbidden room subscription")
            return

    await websocket.accept()
    await ws_hub.subscribe(room, websocket)
    await websocket.send_json(
        {
            "event": "CONNECTED",
            "room": room,
            "timestamp": utc_now().isoformat(),
            "data": {"role": principal.active_role.value},
        }
    )

    try:
        while True:
            try:
                msg = await websocket.receive_json()
            except WebSocketDisconnect:
                raise
            except Exception:
                await websocket.send_json(
                    {
                        "event": "ERROR",
                        "room": room,
                        "timestamp": utc_now().isoformat(),
                        "data": {"detail": "Invalid JSON message frame."},
                    }
                )
                continue
            if not isinstance(msg, dict):
                continue
            action = str(msg.get("action", "")).upper()
            if action == "PING":
                await websocket.send_json(
                    {"event": "PONG", "room": room, "timestamp": utc_now().isoformat()}
                )
            elif action == "LOCATION_PING" and RoleCode.DELIVERY_PARTNER in principal.roles:
                from decimal import Decimal
                from app.modules.deliveries.schemas import LocationPingRequest
                from app.modules.deliveries.service import DeliveryService

                try:
                    delivery_id = uuid.UUID(str(msg["delivery_id"]))
                    ping = LocationPingRequest(
                        latitude=Decimal(str(msg["latitude"])),
                        longitude=Decimal(str(msg["longitude"])),
                        heading=(
                            Decimal(str(msg["heading"]))
                            if msg.get("heading") is not None
                            else None
                        ),
                        speed_mps=(
                            Decimal(str(msg["speed_mps"]))
                            if msg.get("speed_mps") is not None
                            else None
                        ),
                        accuracy_m=(
                            Decimal(str(msg["accuracy_m"]))
                            if msg.get("accuracy_m") is not None
                            else None
                        ),
                    )
                    async with _open_ws_db(websocket) as tx_db:
                        res = await DeliveryService(tx_db).record_location_ping(
                            principal, delivery_id, ping
                        )
                    await websocket.send_json(
                        {
                            "event": "LOCATION_ACK",
                            "room": room,
                            "timestamp": utc_now().isoformat(),
                            "data": res.model_dump(mode="json"),
                        }
                    )
                except Exception as exc:
                    logger.warning("WebSocket LOCATION_PING error in room %s: %s", room, exc)
                    await websocket.send_json(
                        {
                            "event": "ERROR",
                            "room": room,
                            "timestamp": utc_now().isoformat(),
                            "data": {"detail": str(exc)},
                        }
                    )
    except WebSocketDisconnect:
        pass
    finally:
        ws_hub.unsubscribe_all(websocket)
