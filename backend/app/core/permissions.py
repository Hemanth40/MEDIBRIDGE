"""Server-side RBAC enforcement and authenticated principal extraction."""

from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from enum import Enum
from typing import Any
import uuid

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.exceptions import AuthenticationError, AuthorizationError
from app.core.security import decode_access_token


class RoleCode(str, Enum):
    """Canonical MediBridge platform roles."""

    CUSTOMER = "CUSTOMER"
    ADMIN_PHARMACIST = "ADMIN_PHARMACIST"
    PARTNER_PHARMACY = "PARTNER_PHARMACY"
    DELIVERY_PARTNER = "DELIVERY_PARTNER"


SELF_REGISTRABLE_ROLES: frozenset[RoleCode] = frozenset(
    {
        RoleCode.CUSTOMER,
        RoleCode.PARTNER_PHARMACY,
        RoleCode.DELIVERY_PARTNER,
    }
)


@dataclass(frozen=True, slots=True)
class CurrentPrincipal:
    """Verified authenticated user context resolved from DB on every request."""

    user_id: uuid.UUID
    email: str
    phone: str
    full_name: str
    roles: tuple[RoleCode, ...]
    active_role: RoleCode
    is_active: bool
    is_verified: bool

    def has_role(self, role: RoleCode) -> bool:
        return role in self.roles


_bearer_scheme = HTTPBearer(auto_error=False)


async def resolve_principal_from_token(
    db: AsyncSession, token: str
) -> CurrentPrincipal:
    """Authenticate raw JWT and confirm live DB account + active roles."""
    payload = decode_access_token(token)
    try:
        user_id = uuid.UUID(str(payload["sub"]))
    except ValueError as exc:
        raise AuthenticationError("Invalid user subject in token.") from exc

    # Lazy import avoids circular imports with auth models.
    from app.modules.auth.models import User, UserRole

    stmt = (
        select(User)
        .options(selectinload(User.user_roles).selectinload(UserRole.role))
        .where(User.id == user_id)
    )
    user = (await db.execute(stmt)).scalar_one_or_none()
    if user is None:
        raise AuthenticationError("User account no longer exists.")
    if not user.is_active:
        raise AuthorizationError("User account has been deactivated.")

    active_roles: list[RoleCode] = []
    for ur in user.user_roles:
        if ur.is_active and ur.role is not None:
            try:
                active_roles.append(RoleCode(ur.role.code))
            except ValueError:
                continue

    if not active_roles:
        raise AuthorizationError("No active roles assigned to this account.")

    claimed_active = payload.get("active_role")
    try:
        active_role = (
            RoleCode(claimed_active)
            if claimed_active and RoleCode(claimed_active) in active_roles
            else active_roles[0]
        )
    except ValueError:
        active_role = active_roles[0]

    return CurrentPrincipal(
        user_id=user.id,
        email=user.email,
        phone=user.phone,
        full_name=user.full_name,
        roles=tuple(active_roles),
        active_role=active_role,
        is_active=user.is_active,
        is_verified=user.is_verified,
    )


async def get_current_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> CurrentPrincipal:
    """Authenticate Bearer JWT and confirm live DB account + active roles."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Authentication credentials were not provided.")
    return await resolve_principal_from_token(db, credentials.credentials)


def require_roles(
    *allowed_roles: RoleCode,
) -> Callable[..., Coroutine[Any, Any, CurrentPrincipal]]:
    """Dependency enforcing that the caller possesses at least one allowed role."""
    allowed_set = set(allowed_roles)

    async def _guard(
        principal: CurrentPrincipal = Depends(get_current_principal),
    ) -> CurrentPrincipal:
        if not any(role in allowed_set for role in principal.roles):
            raise AuthorizationError(
                "You do not have permission to access this resource.",
                details={"required_roles": [r.value for r in allowed_roles]},
            )
        return principal

    return _guard
