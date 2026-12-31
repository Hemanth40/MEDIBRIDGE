"""FastAPI routes for authentication, session management, and admin audit inspection."""

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import AuditLog
from app.core.database import get_db
from app.core.permissions import CurrentPrincipal, RoleCode, get_current_principal, require_roles
from app.core.rate_limit import extract_client_ip, rate_limit_dependency
from app.modules.auth.models import User
from app.modules.auth.schemas import (
    AuditLogOut,
    AuthTokenResponse,
    ForgotPasswordRequest,
    LoginRequest,
    LogoutRequest,
    MessageResponse,
    PharmacistProfileOut,
    PharmacistProfileUpsert,
    RefreshTokenRequest,
    RegisterRequest,
    ResetPasswordRequest,
    SwitchRoleRequest,
    UserSummary,
)
from app.modules.auth.service import AuthService

router = APIRouter(tags=["auth"])


def _client_ip(request: Request) -> str | None:
    return extract_client_ip(request)


@router.post(
    "/auth/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_dependency("auth:register", max_requests=10, window_seconds=60))],
)
async def register(
    payload: RegisterRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    return await AuthService(db).register(payload, ip_address=_client_ip(request))


@router.post(
    "/auth/login",
    response_model=AuthTokenResponse,
    dependencies=[Depends(rate_limit_dependency("auth:login", max_requests=12, window_seconds=60))],
)
async def login(
    payload: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    return await AuthService(db).login(payload, ip_address=_client_ip(request))


@router.post("/auth/refresh", response_model=AuthTokenResponse)
async def refresh_token(
    payload: RefreshTokenRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    return await AuthService(db).refresh(payload, ip_address=_client_ip(request))


@router.post("/auth/logout", response_model=MessageResponse)
async def logout(
    payload: LogoutRequest,
    request: Request,
    principal: CurrentPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    return await AuthService(db).logout(principal, payload, ip_address=_client_ip(request))


@router.post(
    "/auth/forgot-password",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit_dependency("auth:forgot", max_requests=6, window_seconds=60))],
)
async def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    return await AuthService(db).forgot_password(payload, ip_address=_client_ip(request))


@router.post(
    "/auth/reset-password",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit_dependency("auth:reset", max_requests=6, window_seconds=60))],
)
async def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    return await AuthService(db).reset_password(payload, ip_address=_client_ip(request))


@router.get("/auth/me", response_model=UserSummary)
async def get_me(
    principal: CurrentPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> UserSummary:
    return await AuthService(db).get_me(principal)


@router.post("/auth/switch-role", response_model=AuthTokenResponse)
async def switch_role(
    payload: SwitchRoleRequest,
    request: Request,
    principal: CurrentPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    return await AuthService(db).switch_role(principal, payload, ip_address=_client_ip(request))


def _humanize_audit_summary(row: AuditLog, actor_name: str | None) -> str:
    who = actor_name or (row.actor_role or "System").replace("_", " ").title()
    state = row.after_state or {}
    action = row.action

    role_labels = {
        "CUSTOMER": "Customer",
        "PARTNER_PHARMACY": "Partner Pharmacy",
        "DELIVERY_PARTNER": "Delivery Partner",
        "ADMIN_PHARMACIST": "Pharmacist Admin",
    }
    if action == "USER_LOGIN":
        return f"{who} signed in"
    if action == "USER_REGISTERED":
        role_lbl = role_labels.get(str(state.get("role", "")), "member")
        return f"{who} registered as {role_lbl}"
    if action == "PARTNER_VERIFICATION_UPDATED":
        status_val = str(state.get("verification_status", "updated")).lower()
        return f"{who} set pharmacy verification to {status_val}"
    if action == "DELIVERY_PARTNER_VERIFICATION_UPDATED":
        status_val = str(state.get("verification_status", "updated")).lower()
        return f"{who} set delivery rider status to {status_val}"
    if action == "DELIVERY_AVAILABILITY_UPDATED":
        avail = str(state.get("availability_status", "updated")).lower()
        return f"{who} switched availability {avail}"
    if action == "PARTNER_OPERATING_STATUS_UPDATED":
        op = str(state.get("operating_status", "updated")).lower()
        return f"{who} marked store {op}"
    if action == "HUB_STOCK_IN":
        return f"{who} stocked Hub batch {state.get('batch_number', '')}".strip()
    if action == "CUSTOMER_STATUS_UPDATED":
        state_lbl = "activated" if state.get("is_active") else "deactivated"
        return f"{who} {state_lbl} a customer account"
    readable_action = action.replace("_", " ").lower().capitalize()
    return f"{who} · {readable_action}"


@router.get("/admin/audit-logs", response_model=list[AuditLogOut])
async def list_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    role: str | None = Query(default=None),
    exclude_logins: bool = Query(default=False),
    _admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> list[AuditLogOut]:
    stmt = select(AuditLog)
    if role:
        stmt = stmt.where(AuditLog.actor_role == role.upper())
    if exclude_logins:
        stmt = stmt.where(AuditLog.action != "USER_LOGIN")
    rows = (
        await db.execute(stmt.order_by(desc(AuditLog.created_at)).limit(limit))
    ).scalars().all()

    actor_ids = {r.actor_user_id for r in rows if r.actor_user_id is not None}
    users_by_id: dict = {}
    if actor_ids:
        user_rows = (
            await db.execute(select(User).where(User.id.in_(actor_ids)))
        ).scalars().all()
        users_by_id = {u.id: u for u in user_rows}

    out: list[AuditLogOut] = []
    for row in rows:
        item = AuditLogOut.model_validate(row)
        actor = users_by_id.get(row.actor_user_id) if row.actor_user_id else None
        item.actor_name = actor.full_name if actor else None
        item.actor_email = actor.email if actor else None
        item.summary = _humanize_audit_summary(row, item.actor_name)
        out.append(item)
    return out


@router.get("/admin/pharmacist-profile", response_model=PharmacistProfileOut | None)
async def get_admin_pharmacist_profile(
    admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> PharmacistProfileOut | None:
    return await AuthService(db).get_pharmacist_profile(admin)


@router.put("/admin/pharmacist-profile", response_model=PharmacistProfileOut)
async def upsert_admin_pharmacist_profile(
    payload: PharmacistProfileUpsert,
    request: Request,
    admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> PharmacistProfileOut:
    return await AuthService(db).upsert_pharmacist_profile(
        admin, payload, ip_address=_client_ip(request)
    )
