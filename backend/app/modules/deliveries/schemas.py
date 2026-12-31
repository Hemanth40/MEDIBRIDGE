"""Pydantic schemas for Phase 7 deliveries, live tracking, routing, and OTP proof of delivery."""

from datetime import datetime
from decimal import Decimal
from typing import Literal
import uuid

from pydantic import BaseModel, Field


class DeliveryPartnerOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    full_name: str | None = None
    phone: str | None = None
    vehicle_type: str
    vehicle_registration: str
    driving_license_number: str
    verification_status: str
    availability_status: str
    current_latitude: Decimal | None
    current_longitude: Decimal | None
    last_location_at: datetime | None
    verified_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class DeliveryVerificationAction(BaseModel):
    decision: str = Field(pattern=r"^(APPROVED|SUSPENDED|REJECTED)$")


class DeliveryAvailabilityUpdate(BaseModel):
    availability_status: Literal["ONLINE", "OFFLINE"]


class AdminAssignDeliveryRequest(BaseModel):
    delivery_partner_id: uuid.UUID


class DeliveryAssignmentRejectRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class DeliveryFailRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)
    return_to_source: bool = False


class LocationPingRequest(BaseModel):
    latitude: Decimal = Field(ge=Decimal("-90"), le=Decimal("90"))
    longitude: Decimal = Field(ge=Decimal("-180"), le=Decimal("180"))
    heading: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("360"))
    speed_mps: Decimal | None = Field(default=None, ge=Decimal("0"))
    accuracy_m: Decimal | None = Field(default=None, ge=Decimal("0"))
    recorded_at: datetime | None = None


class VerifyPodRequest(BaseModel):
    otp: str = Field(min_length=4, max_length=10)
    receiver_name: str | None = Field(default=None, max_length=120)
    signature_base64: str | None = Field(default=None, max_length=250000)


class DeliveryEventOut(BaseModel):
    id: uuid.UUID
    event_type: str
    actor_user_id: uuid.UUID | None
    latitude: Decimal | None
    longitude: Decimal | None
    metadata_json: dict
    created_at: datetime

    model_config = {"from_attributes": True}


class DeliveryAssignmentOut(BaseModel):
    id: uuid.UUID
    delivery_partner_id: uuid.UUID
    status: str
    rejection_reason: str | None
    responded_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class DeliveryLocationOut(BaseModel):
    id: uuid.UUID
    latitude: Decimal
    longitude: Decimal
    heading: Decimal | None
    speed_mps: Decimal | None
    accuracy_m: Decimal | None
    recorded_at: datetime

    model_config = {"from_attributes": True}


class DeliverySummaryOut(BaseModel):
    id: uuid.UUID
    delivery_code: str
    fulfilment_id: uuid.UUID
    order_id: uuid.UUID
    order_number: str
    package_code: str
    fulfilment_status: str
    delivery_partner_id: uuid.UUID | None
    driver_name: str | None = None
    driver_phone: str | None = None
    driver_vehicle: str | None = None
    pickup_type: str
    pickup_location_id: uuid.UUID
    pickup_name: str
    pickup_address: str
    handover_mode: str
    pickup_latitude: Decimal
    pickup_longitude: Decimal
    drop_latitude: Decimal
    drop_longitude: Decimal
    drop_label: str
    meet_landmark: str | None
    status: str
    estimated_distance_m: int | None
    estimated_duration_s: int | None
    last_known_latitude: Decimal | None
    last_known_longitude: Decimal | None
    last_location_at: datetime | None
    location_stale: bool = False
    assigned_at: datetime | None
    picked_up_at: datetime | None
    delivered_at: datetime | None
    pod_verified: bool = False
    pod_attempts_used: int = 0
    pod_max_attempts: int = 5
    pod_expires_at: datetime | None = None
    pod_locked_until: datetime | None = None
    active_assignment_id: uuid.UUID | None = None
    active_assignment_status: str | None = None
    events: list[DeliveryEventOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class DeliveryRouteOut(BaseModel):
    delivery_id: uuid.UUID
    route_source: str
    distance_m: int
    duration_s: int
    pickup_latitude: Decimal
    pickup_longitude: Decimal
    drop_latitude: Decimal
    drop_longitude: Decimal
    last_known_latitude: Decimal | None
    last_known_longitude: Decimal | None
    last_location_at: datetime | None
    geometry_coordinates: list[list[float]]


class PodOtpOut(BaseModel):
    delivery_id: uuid.UUID
    fulfilment_id: uuid.UUID
    otp: str
    expires_at: datetime
    attempts_used: int
    max_attempts: int
    locked_until: datetime | None
    verified_at: datetime | None


class LocationPingResultOut(BaseModel):
    delivery_id: uuid.UUID
    latitude: Decimal
    longitude: Decimal
    last_location_at: datetime
    persisted_breadcrumb: bool
    tracking_active: bool


class DeliveryDashboardOut(BaseModel):
    driver: DeliveryPartnerOut
    active_delivery: DeliverySummaryOut | None
    offered_assignments: list[DeliverySummaryOut]
    completed_count: int
    estimated_earnings: Decimal
