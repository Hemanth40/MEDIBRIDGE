"""Delivery partner, deliveries, assignments, throttled breadcrumbs, events, and POD models."""

from datetime import datetime
from decimal import Decimal
from typing import Any
import uuid

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin, utc_now


class DeliveryPartner(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "delivery_partners"
    __table_args__ = (
        Index("ix_delivery_partners_status", "verification_status", "availability_status"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), unique=True, nullable=False
    )
    vehicle_type: Mapped[str] = mapped_column(String(24), nullable=False)
    vehicle_registration: Mapped[str] = mapped_column(String(32), nullable=False)
    driving_license_number: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False
    )
    verification_status: Mapped[str] = mapped_column(
        String(24), default="PENDING", nullable=False
    )
    availability_status: Mapped[str] = mapped_column(
        String(24), default="OFFLINE", nullable=False
    )
    current_latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    current_longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    last_location_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    verified_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Delivery(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "deliveries"
    __table_args__ = (
        Index("ix_del_driver_status", "delivery_partner_id", "status"),
        Index("ix_del_order", "order_id"),
    )

    delivery_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    fulfilment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("fulfilments.id", name="fk_del_ful", ondelete="RESTRICT"),
        unique=True,
        nullable=False,
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("orders.id", name="fk_del_order", ondelete="RESTRICT"),
        nullable=False,
    )
    delivery_partner_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("delivery_partners.id", name="fk_del_driver", ondelete="RESTRICT"),
        nullable=True,
    )
    pickup_type: Mapped[str] = mapped_column(String(16), nullable=False)
    pickup_location_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("inventory_locations.id", name="fk_del_pickup_loc", ondelete="RESTRICT"),
        nullable=False,
    )
    handover_mode: Mapped[str] = mapped_column(String(24), nullable=False)
    pickup_latitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    pickup_longitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    drop_latitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    drop_longitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    drop_label: Mapped[str] = mapped_column(String(255), nullable=False)
    meet_landmark: Mapped[str | None] = mapped_column(String(200), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    estimated_distance_m: Mapped[int | None] = mapped_column(Integer, nullable=True)
    estimated_duration_s: Mapped[int | None] = mapped_column(Integer, nullable=True)
    route_source: Mapped[str | None] = mapped_column(String(32), nullable=True)
    route_geometry_json: Mapped[list[list[float]] | None] = mapped_column(
        JSON, nullable=True
    )
    last_known_latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    last_known_longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    last_location_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    picked_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    assignments: Mapped[list["DeliveryAssignment"]] = relationship(
        back_populates="delivery",
        cascade="all, delete-orphan",
        order_by="DeliveryAssignment.created_at.desc()",
    )
    events: Mapped[list["DeliveryEvent"]] = relationship(
        back_populates="delivery",
        cascade="all, delete-orphan",
        order_by="DeliveryEvent.created_at.asc()",
    )
    pod: Mapped["ProofOfDelivery | None"] = relationship(
        back_populates="delivery",
        uselist=False,
        cascade="all, delete-orphan",
    )


class DeliveryAssignment(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "delivery_assignments"
    __table_args__ = (
        Index("ix_del_assign_del_time", "delivery_id", "created_at"),
    )

    delivery_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("deliveries.id", name="fk_del_assign_del", ondelete="CASCADE"),
        nullable=False,
    )
    delivery_partner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("delivery_partners.id", name="fk_del_assign_drv", ondelete="RESTRICT"),
        nullable=False,
    )
    assigned_by_admin_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", name="fk_del_assign_admin", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    responded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        server_default=func.now(),
        nullable=False,
    )

    delivery: Mapped["Delivery"] = relationship(back_populates="assignments")


class DeliveryLocation(Base, UUIDPrimaryKeyMixin):
    """Throttled location breadcrumb persisted only when moved >= 30m or elapsed >= 30s."""

    __tablename__ = "delivery_locations"
    __table_args__ = (
        Index("ix_del_loc_del_time", "delivery_id", "recorded_at"),
    )

    delivery_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("deliveries.id", name="fk_del_loc_del", ondelete="CASCADE"),
        nullable=False,
    )
    delivery_partner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("delivery_partners.id", name="fk_del_loc_drv", ondelete="RESTRICT"),
        nullable=False,
    )
    latitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    longitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    heading: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    speed_mps: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    accuracy_m: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        server_default=func.now(),
        nullable=False,
    )


class DeliveryEvent(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "delivery_events"
    __table_args__ = (
        Index("ix_del_events_del_time", "delivery_id", "created_at"),
    )

    delivery_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("deliveries.id", name="fk_del_ev_del", ondelete="CASCADE"),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", name="fk_del_ev_actor", ondelete="SET NULL"),
        nullable=True,
    )
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        server_default=func.now(),
        nullable=False,
    )

    delivery: Mapped["Delivery"] = relationship(back_populates="events")


class ProofOfDelivery(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "proof_of_delivery"
    __table_args__ = (
        CheckConstraint(
            "attempts_used >= 0 AND max_attempts > 0",
            name="ck_pod_attempts_bounds",
        ),
    )

    delivery_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("deliveries.id", name="fk_pod_del", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    otp_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    otp_encrypted: Mapped[str] = mapped_column(String(512), nullable=False)
    otp_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    attempts_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_by_driver_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("delivery_partners.id", name="fk_pod_drv", ondelete="SET NULL"),
        nullable=True,
    )
    signature_storage_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    receiver_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        server_default=func.now(),
        nullable=False,
    )

    delivery: Mapped["Delivery"] = relationship(back_populates="pod")
