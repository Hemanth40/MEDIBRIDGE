"""Audit logging helper for sensitive operations across all modules."""

from contextvars import ContextVar
from datetime import datetime
from typing import Any
import uuid

_REQUEST_ID_CTX: ContextVar[str | None] = ContextVar("medibridge_request_id", default=None)


def set_request_id(request_id: str | None) -> None:
    """Bind current HTTP request ID into async context."""
    _REQUEST_ID_CTX.set(request_id)


def get_request_id() -> str | None:
    """Return active HTTP request ID for audit & error correlation."""
    return _REQUEST_ID_CTX.get()

from sqlalchemy import DateTime, JSON, String, Text, Uuid, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from app.core.config import get_settings
from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin, utc_now

RX_WAIVER_SETTING_KEY = "allow_orders_without_prescription"


class AuditLog(Base, UUIDPrimaryKeyMixin):
    """Immutable audit log recording who changed what, when, and how."""

    __tablename__ = "audit_logs"

    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True, index=True
    )
    actor_role: Mapped[str | None] = mapped_column(String(32), nullable=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    resource_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    before_state: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    after_state: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )


class ApplicationSetting(Base, TimestampMixin):
    """Platform-wide configuration stored in PostgreSQL."""

    __tablename__ = "application_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True
    )


async def record_audit_log(
    db: AsyncSession,
    *,
    actor_user_id: uuid.UUID | None,
    actor_role: str | None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    before_state: dict[str, Any] | None = None,
    after_state: dict[str, Any] | None = None,
    ip_address: str | None = None,
    request_id: str | None = None,
) -> AuditLog:
    """Append an audit entry inside the caller's database transaction."""
    entry = AuditLog(
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        before_state=before_state,
        after_state=after_state,
        ip_address=ip_address,
        request_id=request_id or get_request_id(),
    )
    db.add(entry)
    return entry


async def is_rx_waiver_enabled(db: AsyncSession) -> bool:
    """Return True only when non-production testing Rx-waiver policy is enabled."""
    if get_settings().is_production:
        return False
    row = (
        await db.execute(
            select(ApplicationSetting).where(
                ApplicationSetting.key == RX_WAIVER_SETTING_KEY
            )
        )
    ).scalar_one_or_none()
    if row is None or not isinstance(row.value_json, dict):
        return False
    return bool(row.value_json.get("enabled", False))
