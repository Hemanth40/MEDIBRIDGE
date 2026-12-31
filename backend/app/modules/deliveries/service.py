"""Delivery dispatch, direct Hub/Partner pickups, throttled live tracking, and OTP POD service."""

import base64
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import secrets
import uuid

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit import record_audit_log
from app.core.database import utc_now
from app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    MediBridgeError,
    NotFoundError,
)
from app.core.permissions import CurrentPrincipal, RoleCode
from app.core.security import (
    compute_otp_hmac,
    decrypt_pod_otp,
    encrypt_pod_otp,
    generate_numeric_otp,
    verify_otp_hmac,
)
from app.core.storage import PrivateFileStorage
from app.modules.auth.models import User
from app.modules.customers.models import CustomerAddress, CustomerProfile
from app.modules.deliveries.models import (
    Delivery,
    DeliveryAssignment,
    DeliveryEvent,
    DeliveryLocation,
    DeliveryPartner,
    ProofOfDelivery,
)
from app.modules.deliveries.routing import (
    fetch_osrm_or_fallback_route,
    haversine_meters,
)
from app.modules.deliveries.schemas import (
    AdminAssignDeliveryRequest,
    DeliveryAssignmentRejectRequest,
    DeliveryAvailabilityUpdate,
    DeliveryDashboardOut,
    DeliveryEventOut,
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
from app.modules.deliveries.state_machine import (
    DeliveryStatus,
    assert_delivery_transition,
)
from app.modules.deliveries.ws import (
    ActiveTrackState,
    active_track_cache,
    ws_hub,
)
from app.modules.fulfilment.models import Fulfilment
from app.modules.fulfilment.service import FulfilmentService
from app.modules.fulfilment.state_machine import (
    FulfilmentStatus,
    assert_fulfilment_transition,
)
from app.modules.inventory.models import InventoryLocation
from app.modules.inventory.service import InventoryService
from app.modules.notifications.service import NotificationService
from app.modules.orders.models import Order
from app.modules.partners.service import PartnerService
from app.modules.payments.service import PaymentService
from app.modules.procurement.models import ProcurementEvent, ProcurementRequest
from app.modules.procurement.state_machine import ProcurementStatus

BREADCRUMB_MIN_METERS = 30.0
BREADCRUMB_MIN_SECONDS = 30.0
LOCATION_STALE_SECONDS = 120.0
POD_OTP_TTL_MINUTES = 15
POD_LOCK_MINUTES = 10
DELIVERY_BASE_PAYOUT = Decimal("45.00")


def _gen_delivery_code() -> str:
    return f"DEL-{secrets.token_hex(3).upper()}"


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


class DeliveryService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _require_driver(
        self, user_id: uuid.UUID, *, require_approved: bool = False
    ) -> DeliveryPartner:
        driver = (
            await self.db.execute(
                select(DeliveryPartner).where(DeliveryPartner.user_id == user_id)
            )
        ).scalar_one_or_none()
        if driver is None:
            raise NotFoundError("Delivery partner profile not found.")
        if require_approved and driver.verification_status != "APPROVED":
            raise AuthorizationError(
                f"Delivery partner is {driver.verification_status}. Admin approval required."
            )
        return driver

    async def _load_delivery(
        self, delivery_id: uuid.UUID, *, for_update: bool = False
    ) -> Delivery:
        stmt = (
            select(Delivery)
            .options(
                selectinload(Delivery.assignments),
                selectinload(Delivery.events),
                selectinload(Delivery.pod),
            )
            .where(Delivery.id == delivery_id)
            .execution_options(populate_existing=True)
        )
        if for_update:
            stmt = stmt.with_for_update()
        delivery = (await self.db.execute(stmt)).scalar_one_or_none()
        if delivery is None:
            raise NotFoundError("Delivery record not found.")
        return delivery

    async def _serialize_deliveries(
        self, deliveries: list[Delivery]
    ) -> list[DeliverySummaryOut]:
        if not deliveries:
            return []

        order_ids = list({d.order_id for d in deliveries})
        ful_ids = list({d.fulfilment_id for d in deliveries})
        loc_ids = list({d.pickup_location_id for d in deliveries})
        driver_ids = list(
            {d.delivery_partner_id for d in deliveries if d.delivery_partner_id is not None}
        )

        orders = {
            o.id: o
            for o in (
                await self.db.execute(select(Order).where(Order.id.in_(order_ids)))
            )
            .scalars()
            .all()
        }
        fuls = {
            f.id: f
            for f in (
                await self.db.execute(
                    select(Fulfilment).where(Fulfilment.id.in_(ful_ids))
                )
            )
            .scalars()
            .all()
        }
        locs = {
            l.id: l
            for l in (
                await self.db.execute(
                    select(InventoryLocation).where(InventoryLocation.id.in_(loc_ids))
                )
            )
            .scalars()
            .all()
        }
        drivers = (
            {
                dr.id: dr
                for dr in (
                    await self.db.execute(
                        select(DeliveryPartner).where(
                            DeliveryPartner.id.in_(driver_ids)
                        )
                    )
                )
                .scalars()
                .all()
            }
            if driver_ids
            else {}
        )
        driver_user_ids = [dr.user_id for dr in drivers.values()]
        users = (
            {
                u.id: u
                for u in (
                    await self.db.execute(
                        select(User).where(User.id.in_(driver_user_ids))
                    )
                )
                .scalars()
                .all()
            }
            if driver_user_ids
            else {}
        )

        now = utc_now()
        out: list[DeliverySummaryOut] = []
        for d in deliveries:
            order = orders.get(d.order_id)
            ful = fuls.get(d.fulfilment_id)
            loc = locs.get(d.pickup_location_id)
            driver = (
                drivers.get(d.delivery_partner_id)
                if d.delivery_partner_id is not None
                else None
            )
            drv_user = users.get(driver.user_id) if driver is not None else None

            # Merge fresher in-memory hot track if active
            hot = active_track_cache.get(d.id)
            last_lat = d.last_known_latitude
            last_lng = d.last_known_longitude
            last_at = _as_utc(d.last_location_at)
            if hot is not None:
                hot_at = _as_utc(hot.recorded_at)
                if last_at is None or (hot_at is not None and hot_at >= last_at):
                    last_lat = Decimal(f"{hot.latitude:.6f}")
                    last_lng = Decimal(f"{hot.longitude:.6f}")
                    last_at = hot_at

            is_active_transit = d.status in {
                DeliveryStatus.ACCEPTED.value,
                DeliveryStatus.ARRIVED_AT_PICKUP.value,
                DeliveryStatus.PICKED_UP.value,
                DeliveryStatus.IN_TRANSIT.value,
                DeliveryStatus.ARRIVED_AT_CUSTOMER.value,
                DeliveryStatus.AWAITING_POD.value,
            }
            is_stale = False
            if is_active_transit and last_at is not None:
                is_stale = (now - last_at).total_seconds() > LOCATION_STALE_SECONDS

            latest_assign = d.assignments[0] if d.assignments else None
            out.append(
                DeliverySummaryOut(
                    id=d.id,
                    delivery_code=d.delivery_code,
                    fulfilment_id=d.fulfilment_id,
                    order_id=d.order_id,
                    order_number=order.order_number if order else "",
                    package_code=ful.package_code if ful else "",
                    fulfilment_status=ful.status if ful else "",
                    delivery_partner_id=d.delivery_partner_id,
                    driver_name=drv_user.full_name if drv_user else None,
                    driver_phone=drv_user.phone if drv_user else None,
                    driver_vehicle=(
                        f"{driver.vehicle_type} · {driver.vehicle_registration}"
                        if driver
                        else None
                    ),
                    pickup_type=d.pickup_type,
                    pickup_location_id=d.pickup_location_id,
                    pickup_name=loc.name if loc else d.pickup_type,
                    pickup_address=loc.address if loc else "",
                    handover_mode=d.handover_mode,
                    pickup_latitude=d.pickup_latitude,
                    pickup_longitude=d.pickup_longitude,
                    drop_latitude=d.drop_latitude,
                    drop_longitude=d.drop_longitude,
                    drop_label=d.drop_label,
                    meet_landmark=d.meet_landmark,
                    status=d.status,
                    estimated_distance_m=d.estimated_distance_m,
                    estimated_duration_s=d.estimated_duration_s,
                    last_known_latitude=last_lat,
                    last_known_longitude=last_lng,
                    last_location_at=last_at,
                    location_stale=is_stale,
                    assigned_at=d.assigned_at,
                    picked_up_at=d.picked_up_at,
                    delivered_at=d.delivered_at,
                    pod_verified=(d.pod is not None and d.pod.verified_at is not None),
                    pod_attempts_used=d.pod.attempts_used if d.pod else 0,
                    pod_max_attempts=d.pod.max_attempts if d.pod else 5,
                    pod_expires_at=d.pod.otp_expires_at if d.pod else None,
                    pod_locked_until=d.pod.locked_until if d.pod else None,
                    active_assignment_id=latest_assign.id if latest_assign else None,
                    active_assignment_status=latest_assign.status if latest_assign else None,
                    events=[DeliveryEventOut.model_validate(e) for e in d.events],
                    created_at=d.created_at,
                    updated_at=d.updated_at,
                )
            )
        return out

    async def _serialize_one(self, delivery: Delivery) -> DeliverySummaryOut:
        return (await self._serialize_deliveries([delivery]))[0]

    async def _driver_to_out(self, driver: DeliveryPartner) -> DeliveryPartnerOut:
        user = (
            await self.db.execute(select(User).where(User.id == driver.user_id))
        ).scalar_one_or_none()
        return DeliveryPartnerOut(
            id=driver.id,
            user_id=driver.user_id,
            full_name=user.full_name if user else None,
            phone=user.phone if user else None,
            vehicle_type=driver.vehicle_type,
            vehicle_registration=driver.vehicle_registration,
            driving_license_number=driver.driving_license_number,
            verification_status=driver.verification_status,
            availability_status=driver.availability_status,
            current_latitude=driver.current_latitude,
            current_longitude=driver.current_longitude,
            last_location_at=driver.last_location_at,
            verified_at=driver.verified_at,
            created_at=driver.created_at,
        )

    async def get_profile(self, principal: CurrentPrincipal) -> DeliveryPartnerOut:
        driver = await self._require_driver(principal.user_id)
        return await self._driver_to_out(driver)

    async def list_drivers_for_admin(
        self, *, verification_status: str | None = None
    ) -> list[DeliveryPartnerOut]:
        stmt = select(DeliveryPartner).order_by(desc(DeliveryPartner.created_at))
        if verification_status:
            stmt = stmt.where(
                DeliveryPartner.verification_status == verification_status.upper()
            )
        rows = list((await self.db.execute(stmt)).scalars().all())
        if not rows:
            return []
        users = {
            u.id: u
            for u in (
                await self.db.execute(
                    select(User).where(User.id.in_([r.user_id for r in rows]))
                )
            )
            .scalars()
            .all()
        }
        return [
            DeliveryPartnerOut(
                id=r.id,
                user_id=r.user_id,
                full_name=users[r.user_id].full_name if r.user_id in users else None,
                phone=users[r.user_id].phone if r.user_id in users else None,
                vehicle_type=r.vehicle_type,
                vehicle_registration=r.vehicle_registration,
                driving_license_number=r.driving_license_number,
                verification_status=r.verification_status,
                availability_status=r.availability_status,
                current_latitude=r.current_latitude,
                current_longitude=r.current_longitude,
                last_location_at=r.last_location_at,
                verified_at=r.verified_at,
                created_at=r.created_at,
            )
            for r in rows
        ]

    async def verify_driver(
        self,
        admin: CurrentPrincipal,
        driver_id: uuid.UUID,
        payload: DeliveryVerificationAction,
    ) -> DeliveryPartnerOut:
        driver = (
            await self.db.execute(
                select(DeliveryPartner).where(DeliveryPartner.id == driver_id)
            )
        ).scalar_one_or_none()
        if driver is None:
            raise NotFoundError("Delivery partner not found.")

        before = {"verification_status": driver.verification_status}
        driver.verification_status = payload.decision
        driver.verified_by = admin.user_id
        driver.verified_at = utc_now()
        if payload.decision != "APPROVED":
            driver.availability_status = "OFFLINE"

        user = (
            await self.db.execute(select(User).where(User.id == driver.user_id))
        ).scalar_one_or_none()
        if user is not None:
            user.is_verified = payload.decision == "APPROVED"

        await record_audit_log(
            self.db,
            actor_user_id=admin.user_id,
            actor_role=admin.active_role.value,
            action="DELIVERY_PARTNER_VERIFICATION_UPDATED",
            resource_type="delivery_partner",
            resource_id=str(driver.id),
            before_state=before,
            after_state={"verification_status": payload.decision},
        )
        await self.db.commit()
        await self.db.refresh(driver)
        return await self._driver_to_out(driver)

    async def update_availability(
        self, principal: CurrentPrincipal, payload: DeliveryAvailabilityUpdate
    ) -> DeliveryPartnerOut:
        driver = await self._require_driver(principal.user_id, require_approved=True)
        driver.availability_status = payload.availability_status
        await record_audit_log(
            self.db,
            actor_user_id=principal.user_id,
            actor_role=principal.active_role.value,
            action="DELIVERY_AVAILABILITY_UPDATED",
            resource_type="delivery_partner",
            resource_id=str(driver.id),
            after_state={"availability_status": driver.availability_status},
        )
        await self.db.commit()
        await self.db.refresh(driver)
        return await self._driver_to_out(driver)

    async def get_dashboard(self, principal: CurrentPrincipal) -> DeliveryDashboardOut:
        driver = await self._require_driver(principal.user_id)
        rows = list(
            (
                await self.db.execute(
                    select(Delivery)
                    .options(
                        selectinload(Delivery.assignments),
                        selectinload(Delivery.events),
                        selectinload(Delivery.pod),
                    )
                    .where(Delivery.delivery_partner_id == driver.id)
                    .order_by(desc(Delivery.created_at))
                )
            )
            .scalars()
            .all()
        )
        serialized = await self._serialize_deliveries(rows)

        offered = [s for s in serialized if s.status == DeliveryStatus.ASSIGNED.value]
        active = next(
            (
                s
                for s in serialized
                if s.status
                in {
                    DeliveryStatus.ACCEPTED.value,
                    DeliveryStatus.ARRIVED_AT_PICKUP.value,
                    DeliveryStatus.PICKED_UP.value,
                    DeliveryStatus.IN_TRANSIT.value,
                    DeliveryStatus.ARRIVED_AT_CUSTOMER.value,
                    DeliveryStatus.AWAITING_POD.value,
                }
            ),
            None,
        )
        completed_count = sum(
            1 for s in serialized if s.status == DeliveryStatus.DELIVERED.value
        )

        return DeliveryDashboardOut(
            driver=await self._driver_to_out(driver),
            active_delivery=active,
            offered_assignments=offered,
            completed_count=completed_count,
            estimated_earnings=DELIVERY_BASE_PAYOUT * completed_count,
        )

    async def list_driver_deliveries(
        self, principal: CurrentPrincipal
    ) -> list[DeliverySummaryOut]:
        driver = await self._require_driver(principal.user_id)
        rows = list(
            (
                await self.db.execute(
                    select(Delivery)
                    .options(
                        selectinload(Delivery.assignments),
                        selectinload(Delivery.events),
                        selectinload(Delivery.pod),
                    )
                    .where(Delivery.delivery_partner_id == driver.id)
                    .order_by(desc(Delivery.created_at))
                )
            )
            .scalars()
            .all()
        )
        return await self._serialize_deliveries(rows)

    async def list_admin_deliveries(self) -> list[DeliverySummaryOut]:
        rows = list(
            (
                await self.db.execute(
                    select(Delivery)
                    .options(
                        selectinload(Delivery.assignments),
                        selectinload(Delivery.events),
                        selectinload(Delivery.pod),
                    )
                    .order_by(desc(Delivery.created_at))
                )
            )
            .scalars()
            .all()
        )
        return await self._serialize_deliveries(rows)

    async def list_order_deliveries(
        self, principal: CurrentPrincipal, order_id: uuid.UUID
    ) -> list[DeliverySummaryOut]:
        order = (
            await self.db.execute(select(Order).where(Order.id == order_id))
        ).scalar_one_or_none()
        if order is None:
            raise NotFoundError("Order not found.")
        if RoleCode.ADMIN_PHARMACIST not in principal.roles:
            profile = (
                await self.db.execute(
                    select(CustomerProfile).where(
                        CustomerProfile.user_id == principal.user_id
                    )
                )
            ).scalar_one_or_none()
            if profile is None or order.customer_id != profile.id:
                raise AuthorizationError("Not authorized to view deliveries for this order.")

        rows = list(
            (
                await self.db.execute(
                    select(Delivery)
                    .options(
                        selectinload(Delivery.assignments),
                        selectinload(Delivery.events),
                        selectinload(Delivery.pod),
                    )
                    .where(Delivery.order_id == order_id)
                    .order_by(Delivery.created_at.asc())
                )
            )
            .scalars()
            .all()
        )
        return await self._serialize_deliveries(rows)

    async def assign_delivery(
        self,
        admin: CurrentPrincipal,
        fulfilment_id: uuid.UUID,
        payload: AdminAssignDeliveryRequest,
    ) -> DeliverySummaryOut:
        """Assign an approved ONLINE rider to a Hub or direct Partner package."""
        ful = (
            await self.db.execute(
                select(Fulfilment).where(Fulfilment.id == fulfilment_id).with_for_update()
            )
        ).scalar_one_or_none()
        if ful is None:
            raise NotFoundError("Fulfilment package not found.")

        if ful.status not in {
            FulfilmentStatus.STOCK_RESERVED.value,
            FulfilmentStatus.PREPARING.value,
            FulfilmentStatus.READY_FOR_PICKUP.value,
            FulfilmentStatus.FAILED.value,
            FulfilmentStatus.RETURNED.value,
        }:
            raise ConflictError(
                f"Package must have reserved stock / confirmed partner before assigning rider (current: {ful.status})."
            )

        driver = (
            await self.db.execute(
                select(DeliveryPartner).where(
                    DeliveryPartner.id == payload.delivery_partner_id
                )
            )
        ).scalar_one_or_none()
        if driver is None:
            raise NotFoundError("Delivery partner not found.")
        if driver.verification_status != "APPROVED":
            raise ConflictError("Delivery partner is not APPROVED.")
        if driver.availability_status != "ONLINE":
            raise ConflictError("Delivery partner is currently OFFLINE.")

        order = (
            await self.db.execute(select(Order).where(Order.id == ful.order_id))
        ).scalar_one()
        pickup_loc = (
            await self.db.execute(
                select(InventoryLocation).where(
                    InventoryLocation.id == ful.inventory_location_id
                )
            )
        ).scalar_one()
        address = (
            await self.db.execute(
                select(CustomerAddress).where(
                    CustomerAddress.id == order.delivery_address_id
                )
            )
        ).scalar_one()

        pickup_lat = pickup_loc.latitude or Decimal("12.978369")
        pickup_lng = pickup_loc.longitude or Decimal("77.640836")

        if (
            order.handover_mode == "MEET_AT_LOCATION"
            and order.meet_latitude is not None
            and order.meet_longitude is not None
        ):
            drop_lat = order.meet_latitude
            drop_lng = order.meet_longitude
            drop_label = (
                f"Meet-at-Location: {order.meet_landmark}"
                if order.meet_landmark
                else f"Meet Pin ({drop_lat}, {drop_lng})"
            )
        else:
            drop_lat = address.latitude or Decimal("12.971600")
            drop_lng = address.longitude or Decimal("77.594600")
            drop_label = f"{address.address_line1}, {address.city} {address.postal_code}"

        route = await fetch_osrm_or_fallback_route(
            float(pickup_lat), float(pickup_lng), float(drop_lat), float(drop_lng)
        )

        existing = (
            await self.db.execute(
                select(Delivery)
                .options(
                    selectinload(Delivery.assignments),
                    selectinload(Delivery.events),
                    selectinload(Delivery.pod),
                )
                .where(Delivery.fulfilment_id == ful.id)
                .with_for_update()
            )
        ).scalar_one_or_none()

        now = utc_now()
        was_reassigned_from_fail = False
        if existing is not None:
            can_reassign_failed = existing.status == DeliveryStatus.FAILED.value
            can_assign_unclaimed = (
                existing.status == DeliveryStatus.ASSIGNED.value
                and existing.delivery_partner_id is None
            )
            if not can_reassign_failed and not can_assign_unclaimed:
                raise ConflictError(
                    f"Package already has active delivery {existing.delivery_code} ({existing.status})."
                )
            was_reassigned_from_fail = can_reassign_failed
            delivery = existing
            for old_a in delivery.assignments:
                if old_a.status in {"OFFERED", "ACCEPTED"}:
                    old_a.status = "SUPERSEDED"
            delivery.delivery_partner_id = driver.id
            delivery.status = DeliveryStatus.ASSIGNED.value
            delivery.assigned_at = now
            delivery.arrived_pickup_at = None
            delivery.picked_up_at = None
            delivery.arrived_customer_at = None
            delivery.delivered_at = None
            delivery.last_known_latitude = None
            delivery.last_known_longitude = None
            delivery.last_location_at = None
            delivery.estimated_distance_m = route.distance_m
            delivery.estimated_duration_s = route.duration_s
            delivery.route_source = route.route_source
            delivery.route_geometry_json = route.coordinates
        else:
            delivery = Delivery(
                delivery_code=_gen_delivery_code(),
                fulfilment_id=ful.id,
                order_id=order.id,
                delivery_partner_id=driver.id,
                pickup_type=ful.source_type,
                pickup_location_id=pickup_loc.id,
                handover_mode=order.handover_mode,
                pickup_latitude=pickup_lat,
                pickup_longitude=pickup_lng,
                drop_latitude=drop_lat,
                drop_longitude=drop_lng,
                drop_label=drop_label,
                meet_landmark=order.meet_landmark,
                status=DeliveryStatus.ASSIGNED.value,
                estimated_distance_m=route.distance_m,
                estimated_duration_s=route.duration_s,
                route_source=route.route_source,
                route_geometry_json=route.coordinates,
                assigned_at=now,
            )
            self.db.add(delivery)
            await self.db.flush()

        # If re-dispatching a failed/returned package, restore it to READY_FOR_PICKUP
        if ful.status in {
            FulfilmentStatus.FAILED.value,
            FulfilmentStatus.RETURNED.value,
        }:
            ful.status = FulfilmentStatus.READY_FOR_PICKUP.value
            ful.failure_reason = None
        if was_reassigned_from_fail:
            if delivery.pod is not None and delivery.pod.verified_at is None:
                delivery.pod.attempts_used = 0
                delivery.pod.locked_until = None
                delivery.pod.otp_expires_at = now - timedelta(seconds=1)
            order_locked = (
                await self.db.execute(
                    select(Order).where(Order.id == order.id).with_for_update()
                )
            ).scalar_one()
            other_broken = (
                await self.db.execute(
                    select(Fulfilment.id).where(
                        Fulfilment.order_id == order.id,
                        Fulfilment.id != ful.id,
                        Fulfilment.status.in_(
                            [
                                FulfilmentStatus.FAILED.value,
                                FulfilmentStatus.RETURNED.value,
                                FulfilmentStatus.STOCK_CHECK.value,
                            ]
                        ),
                    )
                )
            ).scalar_one_or_none()
            if other_broken is None:
                order_locked.needs_intervention = False
                order_locked.intervention_reason = None
            await FulfilmentService(self.db).sync_order_status_from_fulfilments_in_tx(
                order.id, actor_user_id=admin.user_id
            )

        # Authorize package pickup for handover guard!
        ful.authorized_delivery_id = delivery.id

        assignment = DeliveryAssignment(
            delivery_id=delivery.id,
            delivery_partner_id=driver.id,
            assigned_by_admin_id=admin.user_id,
            status="OFFERED",
        )
        self.db.add(assignment)
        self.db.add(
            DeliveryEvent(
                delivery_id=delivery.id,
                event_type="DELIVERY_ASSIGNED",
                actor_user_id=admin.user_id,
                metadata_json={
                    "delivery_partner_id": str(driver.id),
                    "pickup_type": ful.source_type,
                    "pickup_name": pickup_loc.name,
                },
            )
        )
        await record_audit_log(
            self.db,
            actor_user_id=admin.user_id,
            actor_role=admin.active_role.value,
            action="DELIVERY_ASSIGNED",
            resource_type="delivery",
            resource_id=str(delivery.id),
            after_state={
                "delivery_code": delivery.delivery_code,
                "fulfilment_id": str(ful.id),
                "delivery_partner_id": str(driver.id),
            },
        )
        cust_uid = await self.db.scalar(
            select(CustomerProfile.user_id).where(CustomerProfile.id == order.customer_id)
        )
        notif_svc = NotificationService(self.db)
        await notif_svc.create_in_tx(
            user_id=driver.user_id,
            title="New Delivery Assignment",
            body=f"{delivery.delivery_code} ({ful.source_type}: {pickup_loc.name}) assigned to you.",
            category="DELIVERY",
            reference_type="delivery",
            reference_id=delivery.id,
        )
        if cust_uid is not None:
            await notif_svc.create_in_tx(
                user_id=cust_uid,
                title="Rider Assigned",
                body=f"A delivery partner has been assigned for package {ful.package_code}.",
                category="DELIVERY",
                reference_type="order",
                reference_id=order.id,
            )
        await self.db.commit()

        loaded = await self._load_delivery(delivery.id)
        summary = await self._serialize_one(loaded)
        ev_payload = {
            "delivery_id": str(delivery.id),
            "delivery_code": delivery.delivery_code,
            "order_id": str(order.id),
            "fulfilment_id": str(ful.id),
            "pickup_type": ful.source_type,
            "pickup_name": pickup_loc.name,
        }
        await ws_hub.broadcast(f"delivery:{driver.id}", "DELIVERY_ASSIGNED", ev_payload)
        await ws_hub.broadcast(f"order:{order.id}", "DELIVERY_ASSIGNED", ev_payload)
        await ws_hub.broadcast("admin:ops", "DELIVERY_ASSIGNED", ev_payload)
        if ful.partner_pharmacy_id is not None:
            await ws_hub.broadcast(
                f"partner:{ful.partner_pharmacy_id}", "DELIVERY_ASSIGNED", ev_payload
            )
        return summary

    async def _require_assigned_delivery(
        self, principal: CurrentPrincipal, delivery_id: uuid.UUID, *, for_update: bool = False
    ) -> tuple[DeliveryPartner, Delivery]:
        driver = await self._require_driver(principal.user_id, require_approved=True)
        delivery = await self._load_delivery(delivery_id, for_update=for_update)
        if delivery.delivery_partner_id != driver.id:
            raise AuthorizationError("This delivery is not assigned to you.")
        return driver, delivery

    async def respond_assignment(
        self,
        principal: CurrentPrincipal,
        assignment_id: uuid.UUID,
        *,
        accept: bool,
        reason: str | None = None,
    ) -> DeliverySummaryOut:
        driver = await self._require_driver(principal.user_id, require_approved=True)
        assign = (
            await self.db.execute(
                select(DeliveryAssignment)
                .where(DeliveryAssignment.id == assignment_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if assign is None:
            raise NotFoundError("Delivery assignment not found.")
        if assign.delivery_partner_id != driver.id:
            raise AuthorizationError("This assignment belongs to another delivery partner.")
        if assign.status != "OFFERED":
            raise ConflictError(f"Assignment is already {assign.status}.")

        delivery = await self._load_delivery(assign.delivery_id, for_update=True)
        ful = (
            await self.db.execute(
                select(Fulfilment).where(Fulfilment.id == delivery.fulfilment_id)
            )
        ).scalar_one()

        assign.responded_at = utc_now()
        if accept:
            assert_delivery_transition(delivery.status, DeliveryStatus.ACCEPTED)
            assign.status = "ACCEPTED"
            delivery.status = DeliveryStatus.ACCEPTED.value
            self.db.add(
                DeliveryEvent(
                    delivery_id=delivery.id,
                    event_type="ASSIGNMENT_ACCEPTED",
                    actor_user_id=principal.user_id,
                    metadata_json={},
                )
            )
        else:
            assign.status = "REJECTED"
            assign.rejection_reason = (reason or "").strip()
            delivery.delivery_partner_id = None
            delivery.status = DeliveryStatus.ASSIGNED.value
            ful.authorized_delivery_id = None
            self.db.add(
                DeliveryEvent(
                    delivery_id=delivery.id,
                    event_type="ASSIGNMENT_REJECTED",
                    actor_user_id=principal.user_id,
                    metadata_json={"reason": assign.rejection_reason},
                )
            )
            await ws_hub.broadcast(
                "admin:ops",
                "DELIVERY_ASSIGNMENT_REJECTED",
                {
                    "delivery_id": str(delivery.id),
                    "order_id": str(delivery.order_id),
                    "reason": assign.rejection_reason,
                },
            )

        await record_audit_log(
            self.db,
            actor_user_id=principal.user_id,
            actor_role=principal.active_role.value,
            action="DELIVERY_ASSIGNMENT_ACCEPTED" if accept else "DELIVERY_ASSIGNMENT_REJECTED",
            resource_type="delivery_assignment",
            resource_id=str(assign.id),
            after_state={"status": assign.status, "delivery_status": delivery.status},
        )
        await self.db.commit()
        loaded = await self._load_delivery(delivery.id)
        return await self._serialize_one(loaded)

    async def mark_arrived_pickup(
        self, principal: CurrentPrincipal, delivery_id: uuid.UUID
    ) -> DeliverySummaryOut:
        _driver, delivery = await self._require_assigned_delivery(
            principal, delivery_id, for_update=True
        )
        assert_delivery_transition(delivery.status, DeliveryStatus.ARRIVED_AT_PICKUP)
        delivery.status = DeliveryStatus.ARRIVED_AT_PICKUP.value
        self.db.add(
            DeliveryEvent(
                delivery_id=delivery.id,
                event_type="ARRIVED_AT_PICKUP",
                actor_user_id=principal.user_id,
                metadata_json={"pickup_type": delivery.pickup_type},
            )
        )
        await self.db.commit()
        return await self._serialize_one(await self._load_delivery(delivery.id))

    async def confirm_pickup(
        self, principal: CurrentPrincipal, delivery_id: uuid.UUID
    ) -> DeliverySummaryOut:
        _driver, delivery = await self._require_assigned_delivery(
            principal, delivery_id, for_update=True
        )
        assert_delivery_transition(delivery.status, DeliveryStatus.PICKED_UP)

        ful = (
            await self.db.execute(
                select(Fulfilment)
                .where(Fulfilment.id == delivery.fulfilment_id)
                .with_for_update()
            )
        ).scalar_one()

        if delivery.pickup_type == "HUB":
            if ful.status not in {
                FulfilmentStatus.STOCK_RESERVED.value,
                FulfilmentStatus.PREPARING.value,
                FulfilmentStatus.READY_FOR_PICKUP.value,
            }:
                raise ConflictError(
                    f"Hub package cannot be picked up in status {ful.status}."
                )
            await InventoryService(self.db).commit_fulfilment_deduction_in_tx(
                fulfilment_id=ful.id, actor_user_id=principal.user_id
            )
            ful.status = FulfilmentStatus.PICKED_UP.value
        else:
            if ful.status not in {
                FulfilmentStatus.READY_FOR_PICKUP.value,
                FulfilmentStatus.PICKED_UP.value,
            }:
                raise ConflictError(
                    f"Partner package must be READY_FOR_PICKUP before rider pickup (current: {ful.status})."
                )
            await PartnerService(self.db).commit_partner_handover_in_tx(
                fulfilment_id=ful.id, actor_user_id=principal.user_id
            )
            ful.status = FulfilmentStatus.PICKED_UP.value
            proc = (
                await self.db.execute(
                    select(ProcurementRequest).where(
                        ProcurementRequest.fulfilment_id == ful.id,
                        ProcurementRequest.status.in_(
                            [
                                ProcurementStatus.READY_FOR_PICKUP.value,
                                ProcurementStatus.STOCK_RESERVED.value,
                            ]
                        ),
                    )
                )
            ).scalar_one_or_none()
            if proc is not None:
                proc.status = ProcurementStatus.PICKED_UP.value
                self.db.add(
                    ProcurementEvent(
                        procurement_request_id=proc.id,
                        event_type="RIDER_PICKUP_CONFIRMED",
                        actor_user_id=principal.user_id,
                        metadata_json={"delivery_id": str(delivery.id)},
                    )
                )

        delivery.status = DeliveryStatus.PICKED_UP.value
        delivery.picked_up_at = utc_now()
        self.db.add(
            DeliveryEvent(
                delivery_id=delivery.id,
                event_type="PICKUP_CONFIRMED",
                actor_user_id=principal.user_id,
                metadata_json={"pickup_type": delivery.pickup_type},
            )
        )
        await record_audit_log(
            self.db,
            actor_user_id=principal.user_id,
            actor_role=principal.active_role.value,
            action="DELIVERY_PICKUP_CONFIRMED",
            resource_type="delivery",
            resource_id=str(delivery.id),
            after_state={"status": delivery.status, "fulfilment_status": ful.status},
        )
        await self.db.flush()
        await FulfilmentService(self.db).sync_order_status_from_fulfilments_in_tx(
            delivery.order_id, actor_user_id=principal.user_id
        )
        pickup_order = (
            await self.db.execute(select(Order).where(Order.id == delivery.order_id))
        ).scalar_one_or_none()
        if pickup_order is not None:
            cust_uid = await self.db.scalar(
                select(CustomerProfile.user_id).where(
                    CustomerProfile.id == pickup_order.customer_id
                )
            )
            if cust_uid is not None:
                await NotificationService(self.db).create_in_tx(
                    user_id=cust_uid,
                    title="Package Picked Up",
                    body=f"Rider picked up package {ful.package_code} from {delivery.pickup_type}.",
                    category="DELIVERY",
                    reference_type="order",
                    reference_id=pickup_order.id,
                )
        await self.db.commit()

        payload = {
            "delivery_id": str(delivery.id),
            "order_id": str(delivery.order_id),
            "fulfilment_id": str(ful.id),
        }
        await ws_hub.broadcast(f"order:{delivery.order_id}", "PICKUP_CONFIRMED", payload)
        await ws_hub.broadcast("admin:ops", "PICKUP_CONFIRMED", payload)
        return await self._serialize_one(await self._load_delivery(delivery.id))

    async def _ensure_active_pod_in_tx(
        self, delivery: Delivery, *, force_rotate: bool = False
    ) -> tuple[ProofOfDelivery, str]:
        now = utc_now()
        existing = (
            await self.db.execute(
                select(ProofOfDelivery).where(ProofOfDelivery.delivery_id == delivery.id)
            )
        ).scalar_one_or_none()

        if existing is not None:
            locked_until = _as_utc(existing.locked_until)
            expires_at = _as_utc(existing.otp_expires_at)
            if existing.verified_at is not None:
                raise ConflictError("Proof of delivery already verified.")
            if not force_rotate and expires_at and expires_at > now:
                plain = decrypt_pod_otp(existing.otp_encrypted)
                if plain is not None:
                    return existing, plain
            if locked_until and locked_until > now:
                raise MediBridgeError(
                    "POD OTP is temporarily locked after too many failed attempts.",
                    status_code=429,
                    error_code="POD_LOCKED",
                )

        otp = generate_numeric_otp(6)
        otp_hash = compute_otp_hmac(otp, str(delivery.id))
        otp_enc = encrypt_pod_otp(otp)
        expires = now + timedelta(minutes=POD_OTP_TTL_MINUTES)

        if existing is not None:
            existing.otp_hash = otp_hash
            existing.otp_encrypted = otp_enc
            existing.otp_expires_at = expires
            existing.attempts_used = 0
            existing.locked_until = None
            await self.db.flush()
            return existing, otp

        pod = ProofOfDelivery(
            delivery_id=delivery.id,
            otp_hash=otp_hash,
            otp_encrypted=otp_enc,
            otp_expires_at=expires,
            attempts_used=0,
            max_attempts=5,
        )
        self.db.add(pod)
        await self.db.flush()
        return pod, otp

    async def start_transit(
        self, principal: CurrentPrincipal, delivery_id: uuid.UUID
    ) -> DeliverySummaryOut:
        _driver, delivery = await self._require_assigned_delivery(
            principal, delivery_id, for_update=True
        )
        assert_delivery_transition(delivery.status, DeliveryStatus.IN_TRANSIT)

        ful = (
            await self.db.execute(
                select(Fulfilment)
                .where(Fulfilment.id == delivery.fulfilment_id)
                .with_for_update()
            )
        ).scalar_one()
        assert_fulfilment_transition(ful.status, FulfilmentStatus.OUT_FOR_DELIVERY)

        delivery.status = DeliveryStatus.IN_TRANSIT.value
        ful.status = FulfilmentStatus.OUT_FOR_DELIVERY.value
        await self._ensure_active_pod_in_tx(delivery)

        self.db.add(
            DeliveryEvent(
                delivery_id=delivery.id,
                event_type="DELIVERY_STARTED",
                actor_user_id=principal.user_id,
                metadata_json={},
            )
        )
        await self.db.flush()
        await FulfilmentService(self.db).sync_order_status_from_fulfilments_in_tx(
            delivery.order_id, actor_user_id=principal.user_id
        )
        start_order = (
            await self.db.execute(select(Order).where(Order.id == delivery.order_id))
        ).scalar_one_or_none()
        if start_order is not None:
            cust_uid = await self.db.scalar(
                select(CustomerProfile.user_id).where(
                    CustomerProfile.id == start_order.customer_id
                )
            )
            if cust_uid is not None:
                await NotificationService(self.db).create_in_tx(
                    user_id=cust_uid,
                    title="Out for Delivery",
                    body=f"Package {ful.package_code} is on the way. Open tracking for your OTP.",
                    category="DELIVERY",
                    reference_type="order",
                    reference_id=start_order.id,
                )
        await self.db.commit()

        payload = {
            "delivery_id": str(delivery.id),
            "order_id": str(delivery.order_id),
            "fulfilment_id": str(ful.id),
        }
        await ws_hub.broadcast(f"order:{delivery.order_id}", "DELIVERY_STARTED", payload)
        await ws_hub.broadcast("admin:ops", "DELIVERY_STARTED", payload)
        return await self._serialize_one(await self._load_delivery(delivery.id))

    async def record_location_ping(
        self,
        principal: CurrentPrincipal,
        delivery_id: uuid.UUID,
        payload: LocationPingRequest,
    ) -> LocationPingResultOut:
        driver, delivery = await self._require_assigned_delivery(
            principal, delivery_id, for_update=False
        )
        if delivery.status in {
            DeliveryStatus.DELIVERED.value,
            DeliveryStatus.CANCELLED.value,
            DeliveryStatus.FAILED.value,
        }:
            active_track_cache.clear(delivery.id)
            raise ConflictError(
                f"Tracking is stopped for delivery in {delivery.status} state."
            )

        now = _as_utc(payload.recorded_at) or utc_now()
        lat_f = float(payload.latitude)
        lng_f = float(payload.longitude)
        head_f = float(payload.heading) if payload.heading is not None else None
        spd_f = float(payload.speed_mps) if payload.speed_mps is not None else None
        acc_f = float(payload.accuracy_m) if payload.accuracy_m is not None else None

        # Always keep hot cache & last-known timestamp fresh
        prev_cache = active_track_cache.get(delivery.id)
        last_db_lat = prev_cache.last_db_lat if prev_cache else None
        last_db_lng = prev_cache.last_db_lng if prev_cache else None
        last_db_at = prev_cache.last_db_at if prev_cache else None

        if last_db_lat is None or last_db_lng is None or last_db_at is None:
            # Check latest persisted breadcrumb if cache restarted
            prev_row = (
                await self.db.execute(
                    select(DeliveryLocation)
                    .where(DeliveryLocation.delivery_id == delivery.id)
                    .order_by(desc(DeliveryLocation.recorded_at))
                    .limit(1)
                )
            ).scalar_one_or_none()
            if prev_row is not None:
                last_db_lat = float(prev_row.latitude)
                last_db_lng = float(prev_row.longitude)
                last_db_at = _as_utc(prev_row.recorded_at)

        should_persist_breadcrumb = False
        if last_db_lat is None or last_db_lng is None or last_db_at is None:
            should_persist_breadcrumb = True
        else:
            moved_m = haversine_meters(last_db_lat, last_db_lng, lat_f, lng_f)
            elapsed_s = (now - last_db_at).total_seconds()
            if moved_m >= BREADCRUMB_MIN_METERS or elapsed_s >= BREADCRUMB_MIN_SECONDS:
                should_persist_breadcrumb = True

        if should_persist_breadcrumb:
            delivery.last_known_latitude = payload.latitude
            delivery.last_known_longitude = payload.longitude
            delivery.last_location_at = now
            driver.current_latitude = payload.latitude
            driver.current_longitude = payload.longitude
            driver.last_location_at = now

            self.db.add(
                DeliveryLocation(
                    delivery_id=delivery.id,
                    delivery_partner_id=driver.id,
                    latitude=payload.latitude,
                    longitude=payload.longitude,
                    heading=payload.heading,
                    speed_mps=payload.speed_mps,
                    accuracy_m=payload.accuracy_m,
                    recorded_at=now,
                )
            )
            last_db_lat = lat_f
            last_db_lng = lng_f
            last_db_at = now

        active_track_cache.put(
            delivery.id,
            ActiveTrackState(
                latitude=lat_f,
                longitude=lng_f,
                heading=head_f,
                speed_mps=spd_f,
                accuracy_m=acc_f,
                recorded_at=now,
                last_db_lat=last_db_lat,
                last_db_lng=last_db_lng,
                last_db_at=last_db_at,
            ),
        )
        if should_persist_breadcrumb:
            await self.db.commit()

        ws_data = {
            "delivery_id": str(delivery.id),
            "order_id": str(delivery.order_id),
            "fulfilment_id": str(delivery.fulfilment_id),
            "latitude": str(payload.latitude),
            "longitude": str(payload.longitude),
            "heading": str(payload.heading) if payload.heading is not None else None,
            "speed_mps": str(payload.speed_mps) if payload.speed_mps is not None else None,
            "recorded_at": now.isoformat(),
        }
        await ws_hub.broadcast(f"order:{delivery.order_id}", "LOCATION_UPDATED", ws_data)
        await ws_hub.broadcast("admin:ops", "LOCATION_UPDATED", ws_data)

        return LocationPingResultOut(
            delivery_id=delivery.id,
            latitude=payload.latitude,
            longitude=payload.longitude,
            last_location_at=now,
            persisted_breadcrumb=should_persist_breadcrumb,
            tracking_active=True,
        )

    async def mark_arrived_customer(
        self, principal: CurrentPrincipal, delivery_id: uuid.UUID
    ) -> DeliverySummaryOut:
        _driver, delivery = await self._require_assigned_delivery(
            principal, delivery_id, for_update=True
        )
        assert_delivery_transition(delivery.status, DeliveryStatus.ARRIVED_AT_CUSTOMER)
        hot_arr = active_track_cache.get(delivery.id)
        if hot_arr is not None:
            delivery.last_known_latitude = Decimal(f"{hot_arr.latitude:.6f}")
            delivery.last_known_longitude = Decimal(f"{hot_arr.longitude:.6f}")
            delivery.last_location_at = hot_arr.recorded_at
        delivery.status = DeliveryStatus.ARRIVED_AT_CUSTOMER.value
        await self._ensure_active_pod_in_tx(delivery)

        self.db.add(
            DeliveryEvent(
                delivery_id=delivery.id,
                event_type="ARRIVED_AT_CUSTOMER",
                actor_user_id=principal.user_id,
                latitude=delivery.last_known_latitude,
                longitude=delivery.last_known_longitude,
                metadata_json={"handover_mode": delivery.handover_mode},
            )
        )
        await self.db.commit()

        ev_data = {
            "delivery_id": str(delivery.id),
            "order_id": str(delivery.order_id),
            "fulfilment_id": str(delivery.fulfilment_id),
        }
        await ws_hub.broadcast(f"order:{delivery.order_id}", "ARRIVED_AT_CUSTOMER", ev_data)
        await ws_hub.broadcast("admin:ops", "ARRIVED_AT_CUSTOMER", ev_data)
        return await self._serialize_one(await self._load_delivery(delivery.id))

    async def get_customer_pod_otp(
        self,
        principal: CurrentPrincipal,
        order_id: uuid.UUID,
        fulfilment_id: uuid.UUID,
        *,
        regenerate: bool = False,
    ) -> PodOtpOut:
        order = (
            await self.db.execute(select(Order).where(Order.id == order_id))
        ).scalar_one_or_none()
        if order is None:
            raise NotFoundError("Order not found.")

        if RoleCode.ADMIN_PHARMACIST not in principal.roles:
            profile = (
                await self.db.execute(
                    select(CustomerProfile).where(
                        CustomerProfile.user_id == principal.user_id
                    )
                )
            ).scalar_one_or_none()
            if profile is None or order.customer_id != profile.id:
                raise AuthorizationError("Not authorized to view POD OTP for this order.")

        delivery = (
            await self.db.execute(
                select(Delivery).where(
                    Delivery.order_id == order.id,
                    Delivery.fulfilment_id == fulfilment_id,
                )
            )
        ).scalar_one_or_none()
        if delivery is None:
            raise NotFoundError("Delivery has not been dispatched for this package yet.")
        if delivery.status not in {
            DeliveryStatus.IN_TRANSIT.value,
            DeliveryStatus.ARRIVED_AT_CUSTOMER.value,
            DeliveryStatus.AWAITING_POD.value,
        }:
            raise ConflictError(
                f"OTP is available only while delivery is out for delivery (current: {delivery.status})."
            )

        pod, otp = await self._ensure_active_pod_in_tx(delivery, force_rotate=regenerate)
        await self.db.commit()
        return PodOtpOut(
            delivery_id=delivery.id,
            fulfilment_id=delivery.fulfilment_id,
            otp=otp,
            expires_at=pod.otp_expires_at,
            attempts_used=pod.attempts_used,
            max_attempts=pod.max_attempts,
            locked_until=pod.locked_until,
            verified_at=pod.verified_at,
        )

    async def verify_pod(
        self,
        principal: CurrentPrincipal,
        delivery_id: uuid.UUID,
        payload: VerifyPodRequest,
    ) -> DeliverySummaryOut:
        """Strictly verify backend OTP before allowing any delivery completion."""
        driver, delivery = await self._require_assigned_delivery(
            principal, delivery_id, for_update=True
        )
        if delivery.status not in {
            DeliveryStatus.ARRIVED_AT_CUSTOMER.value,
            DeliveryStatus.AWAITING_POD.value,
        }:
            raise ConflictError(
                f"Delivery must arrive at customer before OTP verification (current: {delivery.status})."
            )

        pod = (
            await self.db.execute(
                select(ProofOfDelivery)
                .where(ProofOfDelivery.delivery_id == delivery.id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if pod is None:
            raise ConflictError("No active POD challenge found for this delivery.")
        if pod.verified_at is not None:
            raise ConflictError("Delivery proof of delivery is already verified.")

        now = utc_now()
        locked_until = _as_utc(pod.locked_until)
        expires_at = _as_utc(pod.otp_expires_at)

        if locked_until is not None and locked_until > now:
            raise MediBridgeError(
                "Too many failed OTP attempts. Verification is temporarily locked.",
                status_code=429,
                error_code="POD_LOCKED",
                details={"locked_until": locked_until.isoformat()},
            )

        if expires_at is not None and expires_at < now:
            raise MediBridgeError(
                "Proof-of-delivery OTP has expired. Ask customer to refresh their OTP.",
                status_code=422,
                error_code="POD_OTP_EXPIRED",
            )

        submitted_otp = payload.otp.strip()
        if not verify_otp_hmac(submitted_otp, str(delivery.id), pod.otp_hash):
            pod.attempts_used += 1
            if pod.attempts_used >= pod.max_attempts:
                pod.locked_until = now + timedelta(minutes=POD_LOCK_MINUTES)

            await record_audit_log(
                self.db,
                actor_user_id=principal.user_id,
                actor_role=principal.active_role.value,
                action="POD_VERIFICATION_FAILED",
                resource_type="delivery",
                resource_id=str(delivery.id),
                after_state={
                    "attempts_used": pod.attempts_used,
                    "max_attempts": pod.max_attempts,
                    "locked_until": (
                        pod.locked_until.isoformat() if pod.locked_until else None
                    ),
                },
            )
            # Persist attempt count and lock state BEFORE raising error!
            await self.db.commit()
            raise MediBridgeError(
                f"Invalid delivery OTP ({pod.attempts_used}/{pod.max_attempts} attempts used).",
                status_code=422,
                error_code="POD_OTP_INVALID",
                details={
                    "attempts_used": pod.attempts_used,
                    "max_attempts": pod.max_attempts,
                    "locked": pod.locked_until is not None,
                },
            )

        sig_key: str | None = None
        if payload.signature_base64 and payload.signature_base64.strip():
            raw_sig = payload.signature_base64.strip()
            try:
                sig_bytes = base64.b64decode(raw_sig.split(",")[-1], validate=True)
            except Exception:
                sig_bytes = raw_sig.encode("utf-8")
            sig_key = PrivateFileStorage().save_pod_signature_bytes(
                delivery_id=delivery.id, data=sig_bytes
            )

        pod.verified_at = now
        pod.verified_by_driver_id = driver.id
        pod.receiver_name = (
            payload.receiver_name.strip() if payload.receiver_name else None
        )
        pod.signature_storage_key = sig_key

        assert_delivery_transition(delivery.status, DeliveryStatus.DELIVERED)
        delivery.status = DeliveryStatus.DELIVERED.value
        delivery.delivered_at = now

        ful = (
            await self.db.execute(
                select(Fulfilment)
                .where(Fulfilment.id == delivery.fulfilment_id)
                .with_for_update()
            )
        ).scalar_one()
        assert_fulfilment_transition(ful.status, FulfilmentStatus.DELIVERED)
        ful.status = FulfilmentStatus.DELIVERED.value

        if delivery.pickup_type == "PARTNER":
            proc = (
                await self.db.execute(
                    select(ProcurementRequest).where(
                        ProcurementRequest.fulfilment_id == ful.id,
                        ProcurementRequest.status == ProcurementStatus.PICKED_UP.value,
                    )
                )
            ).scalar_one_or_none()
            if proc is not None:
                proc.status = ProcurementStatus.COMPLETED.value
                self.db.add(
                    ProcurementEvent(
                        procurement_request_id=proc.id,
                        event_type="DELIVERY_COMPLETED",
                        actor_user_id=principal.user_id,
                        metadata_json={"delivery_id": str(delivery.id)},
                    )
                )

        # Halt tracking immediately on completion!
        active_track_cache.clear(delivery.id)

        self.db.add(
            DeliveryEvent(
                delivery_id=delivery.id,
                event_type="POD_VERIFIED",
                actor_user_id=principal.user_id,
                latitude=delivery.last_known_latitude,
                longitude=delivery.last_known_longitude,
                metadata_json={"receiver_name": pod.receiver_name},
            )
        )
        self.db.add(
            DeliveryEvent(
                delivery_id=delivery.id,
                event_type="DELIVERY_COMPLETED",
                actor_user_id=principal.user_id,
                latitude=delivery.last_known_latitude,
                longitude=delivery.last_known_longitude,
                metadata_json={},
            )
        )
        await record_audit_log(
            self.db,
            actor_user_id=principal.user_id,
            actor_role=principal.active_role.value,
            action="POD_VERIFIED_DELIVERED",
            resource_type="delivery",
            resource_id=str(delivery.id),
            after_state={
                "status": delivery.status,
                "fulfilment_status": ful.status,
                "receiver_name": pod.receiver_name,
            },
        )
        await self.db.flush()

        # Parent order only becomes COMPLETED when ALL packages are delivered!
        order_status = await FulfilmentService(self.db).sync_order_status_from_fulfilments_in_tx(
            delivery.order_id, actor_user_id=principal.user_id
        )
        pay_svc = PaymentService(self.db)
        if delivery.pickup_type == "PARTNER":
            await pay_svc.accrue_partner_settlement_in_tx(fulfilment=ful)

        order = (
            await self.db.execute(select(Order).where(Order.id == delivery.order_id))
        ).scalar_one()
        if order_status == "COMPLETED":
            await pay_svc.record_cod_collection_in_tx(
                order=order, actor_user_id=principal.user_id
            )
        cust_uid = await self.db.scalar(
            select(CustomerProfile.user_id).where(CustomerProfile.id == order.customer_id)
        )
        if cust_uid is not None:
            await NotificationService(self.db).create_in_tx(
                user_id=cust_uid,
                title="Package Delivered",
                body=f"Package {ful.package_code} delivered & verified via OTP.",
                category="DELIVERY",
                reference_type="order",
                reference_id=order.id,
            )
        await self.db.commit()

        ev_data = {
            "delivery_id": str(delivery.id),
            "order_id": str(delivery.order_id),
            "fulfilment_id": str(ful.id),
            "order_status": order_status,
        }
        await ws_hub.broadcast(f"order:{delivery.order_id}", "POD_VERIFIED", ev_data)
        await ws_hub.broadcast(f"order:{delivery.order_id}", "DELIVERY_COMPLETED", ev_data)
        await ws_hub.broadcast("admin:ops", "DELIVERY_COMPLETED", ev_data)

        return await self._serialize_one(await self._load_delivery(delivery.id))

    async def get_delivery_and_authorize(
        self, principal: CurrentPrincipal, delivery_id: uuid.UUID
    ) -> Delivery:
        delivery = await self._load_delivery(delivery_id)
        if RoleCode.ADMIN_PHARMACIST in principal.roles:
            return delivery
        if RoleCode.DELIVERY_PARTNER in principal.roles:
            driver = await self._require_driver(principal.user_id)
            if delivery.delivery_partner_id == driver.id:
                return delivery
        if RoleCode.CUSTOMER in principal.roles:
            profile = (
                await self.db.execute(
                    select(CustomerProfile).where(
                        CustomerProfile.user_id == principal.user_id
                    )
                )
            ).scalar_one_or_none()
            order = (
                await self.db.execute(
                    select(Order).where(Order.id == delivery.order_id)
                )
            ).scalar_one_or_none()
            if profile is not None and order is not None and order.customer_id == profile.id:
                return delivery
        raise AuthorizationError("Not authorized to access this delivery.")

    async def get_delivery_detail(
        self, principal: CurrentPrincipal, delivery_id: uuid.UUID
    ) -> DeliverySummaryOut:
        delivery = await self.get_delivery_and_authorize(principal, delivery_id)
        return await self._serialize_one(delivery)

    async def fail_delivery(
        self,
        principal: CurrentPrincipal,
        delivery_id: uuid.UUID,
        payload: DeliveryFailRequest,
    ) -> DeliverySummaryOut:
        """Record an undeliverable / failed delivery and flag the order for Admin intervention."""
        driver, delivery = await self._require_assigned_delivery(
            principal, delivery_id, for_update=True
        )
        assert_delivery_transition(delivery.status, DeliveryStatus.FAILED)

        hot = active_track_cache.get(delivery.id)
        if hot is not None:
            delivery.last_known_latitude = Decimal(f"{hot.latitude:.6f}")
            delivery.last_known_longitude = Decimal(f"{hot.longitude:.6f}")
            delivery.last_location_at = hot.recorded_at

        clean_reason = payload.reason.strip()
        delivery.status = DeliveryStatus.FAILED.value
        active_track_cache.clear(delivery.id)

        ful = (
            await self.db.execute(
                select(Fulfilment)
                .where(Fulfilment.id == delivery.fulfilment_id)
                .with_for_update()
            )
        ).scalar_one()
        assert_fulfilment_transition(ful.status, FulfilmentStatus.FAILED)
        ful.status = FulfilmentStatus.FAILED.value
        ful.failure_reason = clean_reason
        if payload.return_to_source:
            assert_fulfilment_transition(ful.status, FulfilmentStatus.RETURNED)
            ful.status = FulfilmentStatus.RETURNED.value

        order = (
            await self.db.execute(
                select(Order).where(Order.id == delivery.order_id).with_for_update()
            )
        ).scalar_one()
        order.needs_intervention = True
        order.intervention_reason = (
            f"Delivery {delivery.delivery_code} failed for {ful.package_code}: {clean_reason}"
        )

        self.db.add(
            DeliveryEvent(
                delivery_id=delivery.id,
                event_type="DELIVERY_FAILED",
                actor_user_id=principal.user_id,
                latitude=delivery.last_known_latitude,
                longitude=delivery.last_known_longitude,
                metadata_json={
                    "reason": clean_reason,
                    "returned": payload.return_to_source,
                    "driver_id": str(driver.id),
                },
            )
        )
        await FulfilmentService(self.db).sync_order_status_from_fulfilments_in_tx(
            delivery.order_id, actor_user_id=principal.user_id
        )
        await NotificationService(self.db).notify_admins_in_tx(
            title="Delivery Failed",
            body=f"{delivery.delivery_code} ({ful.package_code}) failed: {clean_reason}",
            category="DELIVERY",
            reference_type="order",
            reference_id=order.id,
        )
        await record_audit_log(
            self.db,
            actor_user_id=principal.user_id,
            actor_role=principal.active_role.value,
            action="DELIVERY_FAILED",
            resource_type="delivery",
            resource_id=str(delivery.id),
            after_state={
                "status": delivery.status,
                "fulfilment_status": ful.status,
                "reason": clean_reason,
            },
        )
        await self.db.commit()

        ev_data = {
            "delivery_id": str(delivery.id),
            "order_id": str(delivery.order_id),
            "fulfilment_id": str(ful.id),
            "reason": clean_reason,
        }
        await ws_hub.broadcast(f"order:{delivery.order_id}", "DELIVERY_FAILED", ev_data)
        await ws_hub.broadcast("admin:ops", "DELIVERY_FAILED", ev_data)
        return await self._serialize_one(await self._load_delivery(delivery.id))

    async def get_delivery_route(
        self, principal: CurrentPrincipal, delivery_id: uuid.UUID
    ) -> DeliveryRouteOut:
        delivery = await self.get_delivery_and_authorize(principal, delivery_id)
        if (
            delivery.route_geometry_json
            and delivery.estimated_distance_m is not None
            and delivery.estimated_duration_s is not None
        ):
            route_source = delivery.route_source or "osrm"
            distance_m = delivery.estimated_distance_m
            duration_s = delivery.estimated_duration_s
            coords = delivery.route_geometry_json
        else:
            route = await fetch_osrm_or_fallback_route(
                float(delivery.pickup_latitude),
                float(delivery.pickup_longitude),
                float(delivery.drop_latitude),
                float(delivery.drop_longitude),
            )
            route_source = route.route_source
            distance_m = route.distance_m
            duration_s = route.duration_s
            coords = route.coordinates
        hot = active_track_cache.get(delivery.id)
        last_lat = (
            Decimal(f"{hot.latitude:.6f}")
            if hot is not None
            else delivery.last_known_latitude
        )
        last_lng = (
            Decimal(f"{hot.longitude:.6f}")
            if hot is not None
            else delivery.last_known_longitude
        )
        last_at = hot.recorded_at if hot is not None else delivery.last_location_at

        return DeliveryRouteOut(
            delivery_id=delivery.id,
            route_source=route_source,
            distance_m=distance_m,
            duration_s=duration_s,
            pickup_latitude=delivery.pickup_latitude,
            pickup_longitude=delivery.pickup_longitude,
            drop_latitude=delivery.drop_latitude,
            drop_longitude=delivery.drop_longitude,
            last_known_latitude=last_lat,
            last_known_longitude=last_lng,
            last_location_at=last_at,
            geometry_coordinates=coords,
        )
