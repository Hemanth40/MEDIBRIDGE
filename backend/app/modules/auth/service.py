"""Business logic for authentication, token rotation, role provisioning, and password recovery."""

from datetime import datetime, timedelta, timezone
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_log
from app.core.config import get_settings
from app.core.database import utc_now
from app.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
)
from app.core.permissions import SELF_REGISTRABLE_ROLES, CurrentPrincipal, RoleCode
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    password_needs_rehash,
    verify_password,
)
from app.modules.auth.models import (
    AuthSession,
    PasswordResetToken,
    PharmacistProfile,
    User,
)
from app.modules.auth.repository import AuthRepository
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
from app.modules.customers.models import CustomerProfile
from app.modules.deliveries.models import DeliveryPartner
from app.modules.notifications.service import NotificationService
from app.modules.partners.models import PartnerPharmacy


def _ensure_aware_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class AuthService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = AuthRepository(db)

    async def _resolve_role_verification_status(
        self, user_id: uuid.UUID, active_role: RoleCode
    ) -> str | None:
        if active_role == RoleCode.PARTNER_PHARMACY:
            stmt = select(PartnerPharmacy.verification_status).where(
                PartnerPharmacy.owner_user_id == user_id
            )
            return (await self.db.execute(stmt)).scalar_one_or_none()
        if active_role == RoleCode.DELIVERY_PARTNER:
            stmt = select(DeliveryPartner.verification_status).where(
                DeliveryPartner.user_id == user_id
            )
            return (await self.db.execute(stmt)).scalar_one_or_none()
        if active_role == RoleCode.ADMIN_PHARMACIST:
            stmt = select(PharmacistProfile.is_authorized_reviewer).where(
                PharmacistProfile.user_id == user_id
            )
            authorized = (await self.db.execute(stmt)).scalar_one_or_none()
            return "VERIFIED" if authorized else "PENDING"
        return "ACTIVE"

    async def _issue_tokens(
        self,
        *,
        user: User,
        roles: list[RoleCode],
        active_role: RoleCode,
        device_info: str | None = None,
        ip_address: str | None = None,
    ) -> AuthTokenResponse:
        settings = get_settings()
        access_token, expires_in = create_access_token(
            user_id=user.id,
            roles=[r.value for r in roles],
            active_role=active_role.value,
        )
        raw_refresh = generate_opaque_token(48)
        session_row = AuthSession(
            user_id=user.id,
            active_role=active_role.value,
            refresh_token_hash=hash_token(raw_refresh),
            device_info=device_info,
            ip_address=ip_address,
            expires_at=utc_now() + timedelta(days=settings.refresh_token_expire_days),
        )
        await self.repo.create_session(session_row)

        role_status = await self._resolve_role_verification_status(user.id, active_role)
        summary = UserSummary(
            id=user.id,
            email=user.email,
            phone=user.phone,
            full_name=user.full_name,
            roles=roles,
            active_role=active_role,
            is_active=user.is_active,
            is_verified=user.is_verified,
            role_verification_status=role_status,
            last_login_at=user.last_login_at,
        )
        return AuthTokenResponse(
            access_token=access_token,
            refresh_token=raw_refresh,
            expires_in=expires_in,
            user=summary,
        )

    def _extract_active_roles(self, user: User) -> list[RoleCode]:
        roles: list[RoleCode] = []
        for ur in user.user_roles:
            if ur.is_active and ur.role is not None:
                try:
                    roles.append(RoleCode(ur.role.code))
                except ValueError:
                    continue
        return roles

    async def register(
        self, payload: RegisterRequest, *, ip_address: str | None = None
    ) -> AuthTokenResponse:
        if payload.role not in SELF_REGISTRABLE_ROLES:
            raise AuthorizationError("Requested role cannot be self-registered.")

        normalized_email = payload.email.lower().strip()
        if await self.repo.exists_email_or_phone(normalized_email, payload.phone):
            raise ConflictError("An account with this email or phone already exists.")

        roles_by_code = await self.repo.ensure_roles_seeded()
        target_role = roles_by_code[payload.role.value]

        user = User(
            email=normalized_email,
            phone=payload.phone,
            full_name=payload.full_name.strip(),
            password_hash=hash_password(payload.password),
            is_active=True,
            is_verified=(payload.role == RoleCode.CUSTOMER),
            last_login_at=utc_now(),
        )
        await self.repo.create_user(user)
        await self.repo.assign_role(user_id=user.id, role_id=target_role.id)

        if payload.role == RoleCode.CUSTOMER:
            self.db.add(CustomerProfile(user_id=user.id))
        elif payload.role == RoleCode.PARTNER_PHARMACY and payload.partner_details:
            pd = payload.partner_details
            dup_lic = (
                await self.db.execute(
                    select(PartnerPharmacy.id).where(
                        PartnerPharmacy.drug_license_number == pd.drug_license_number.strip()
                    )
                )
            ).first()
            if dup_lic:
                raise ConflictError("A pharmacy with this drug license number is already registered.")
            partner_row = PartnerPharmacy(
                owner_user_id=user.id,
                pharmacy_name=pd.pharmacy_name.strip(),
                legal_entity_name=pd.legal_entity_name.strip(),
                drug_license_number=pd.drug_license_number.strip(),
                gst_number=pd.gst_number.strip() if pd.gst_number else None,
                contact_phone=payload.phone,
                contact_email=normalized_email,
                address_line1=pd.address_line1.strip(),
                city=pd.city.strip(),
                state=pd.state.strip(),
                postal_code=pd.postal_code.strip(),
                latitude=pd.latitude,
                longitude=pd.longitude,
                verification_status="PENDING",
                operating_status="CLOSED",
            )
            self.db.add(partner_row)
            await self.db.flush()
            await NotificationService(self.db).notify_admins_in_tx(
                title="New Partner Registration",
                body=f"{partner_row.pharmacy_name} ({partner_row.city}) awaits license verification.",
                category="PARTNER",
                reference_type="partner",
                reference_id=partner_row.id,
            )
        elif payload.role == RoleCode.DELIVERY_PARTNER and payload.delivery_details:
            dd = payload.delivery_details
            dup_dl = (
                await self.db.execute(
                    select(DeliveryPartner.id).where(
                        DeliveryPartner.driving_license_number
                        == dd.driving_license_number.strip()
                    )
                )
            ).first()
            if dup_dl:
                raise ConflictError("A delivery partner with this driving license already exists.")
            driver_row = DeliveryPartner(
                user_id=user.id,
                vehicle_type=dd.vehicle_type,
                vehicle_registration=dd.vehicle_registration.strip().upper(),
                driving_license_number=dd.driving_license_number.strip().upper(),
                verification_status="PENDING",
                availability_status="OFFLINE",
            )
            self.db.add(driver_row)
            await self.db.flush()
            await NotificationService(self.db).notify_admins_in_tx(
                title="New Delivery Partner Signup",
                body=f"{user.full_name} ({driver_row.vehicle_type}) registered and awaits approval.",
                category="DELIVERY",
                reference_type="delivery_partner",
                reference_id=driver_row.id,
            )

        await record_audit_log(
            self.db,
            actor_user_id=user.id,
            actor_role=payload.role.value,
            action="USER_REGISTERED",
            resource_type="user",
            resource_id=str(user.id),
            after_state={"email": user.email, "role": payload.role.value},
            ip_address=ip_address,
        )

        tokens = await self._issue_tokens(
            user=user,
            roles=[payload.role],
            active_role=payload.role,
            device_info=payload.device_info,
            ip_address=ip_address,
        )
        await self.db.commit()
        return tokens

    async def get_pharmacist_profile(
        self, admin: CurrentPrincipal
    ) -> PharmacistProfileOut | None:
        prof = (
            await self.db.execute(
                select(PharmacistProfile).where(
                    PharmacistProfile.user_id == admin.user_id
                )
            )
        ).scalar_one_or_none()
        return PharmacistProfileOut.model_validate(prof) if prof else None

    async def upsert_pharmacist_profile(
        self,
        admin: CurrentPrincipal,
        payload: PharmacistProfileUpsert,
        *,
        ip_address: str | None = None,
    ) -> PharmacistProfileOut:
        reg_norm = payload.registration_number.strip()
        dup = (
            await self.db.execute(
                select(PharmacistProfile).where(
                    PharmacistProfile.registration_number == reg_norm,
                    PharmacistProfile.user_id != admin.user_id,
                )
            )
        ).scalar_one_or_none()
        if dup is not None:
            raise ConflictError("Pharmacist registration number is already registered.")

        prof = (
            await self.db.execute(
                select(PharmacistProfile).where(
                    PharmacistProfile.user_id == admin.user_id
                )
            )
        ).scalar_one_or_none()
        now = utc_now()
        if prof is None:
            prof = PharmacistProfile(
                user_id=admin.user_id,
                registration_number=reg_norm,
                licensing_authority=payload.licensing_authority.strip(),
                qualification=payload.qualification.strip() if payload.qualification else None,
                is_authorized_reviewer=True,
                verified_at=now,
            )
            self.db.add(prof)
            action = "PHARMACIST_PROFILE_CREATED"
        else:
            prof.registration_number = reg_norm
            prof.licensing_authority = payload.licensing_authority.strip()
            prof.qualification = (
                payload.qualification.strip() if payload.qualification else None
            )
            prof.is_authorized_reviewer = True
            prof.verified_at = prof.verified_at or now
            action = "PHARMACIST_PROFILE_UPDATED"

        await self.db.flush()
        await record_audit_log(
            self.db,
            actor_user_id=admin.user_id,
            actor_role=admin.active_role.value,
            action=action,
            resource_type="pharmacist_profile",
            resource_id=str(prof.id),
            after_state={"registration_number": prof.registration_number},
            ip_address=ip_address,
        )
        await self.db.commit()
        await self.db.refresh(prof)
        return PharmacistProfileOut.model_validate(prof)

    async def login(
        self, payload: LoginRequest, *, ip_address: str | None = None
    ) -> AuthTokenResponse:
        user = await self.repo.get_user_by_email_or_phone(payload.identifier)
        if user is None or not verify_password(payload.password, user.password_hash):
            raise AuthenticationError("Invalid credentials.")
        if not user.is_active:
            raise AuthorizationError("This account has been deactivated.")

        roles = self._extract_active_roles(user)
        if not roles:
            raise AuthorizationError("No active roles assigned to this account.")

        if payload.preferred_role is not None:
            if payload.preferred_role not in roles:
                raise AuthorizationError(
                    f"Account does not hold role {payload.preferred_role.value}."
                )
            active_role = payload.preferred_role
        else:
            active_role = roles[0]

        if password_needs_rehash(user.password_hash):
            user.password_hash = hash_password(payload.password)
        user.last_login_at = utc_now()

        await record_audit_log(
            self.db,
            actor_user_id=user.id,
            actor_role=active_role.value,
            action="USER_LOGIN",
            resource_type="user",
            resource_id=str(user.id),
            after_state={"active_role": active_role.value},
            ip_address=ip_address,
        )

        tokens = await self._issue_tokens(
            user=user,
            roles=roles,
            active_role=active_role,
            device_info=payload.device_info,
            ip_address=ip_address,
        )
        await self.db.commit()
        return tokens

    async def refresh(
        self, payload: RefreshTokenRequest, *, ip_address: str | None = None
    ) -> AuthTokenResponse:
        token_digest = hash_token(payload.refresh_token)
        session_row = await self.repo.get_session_by_hash(token_digest)
        if session_row is None:
            raise AuthenticationError("Invalid refresh token.")

        now = utc_now()
        if session_row.revoked_at is not None:
            # Refresh token replay detected: revoke all sessions for this user.
            await self.repo.revoke_all_user_sessions(session_row.user_id, revoked_at=now)
            await record_audit_log(
                self.db,
                actor_user_id=session_row.user_id,
                actor_role=None,
                action="REFRESH_REPLAY_DETECTED",
                resource_type="auth_session",
                resource_id=str(session_row.id),
                ip_address=ip_address,
            )
            await self.db.commit()
            raise AuthenticationError("Refresh token was already used or revoked.")

        if _ensure_aware_utc(session_row.expires_at) <= now:
            raise AuthenticationError("Refresh token has expired.")

        user = await self.repo.get_user_by_id(session_row.user_id)
        if user is None or not user.is_active:
            raise AuthenticationError("Account is inactive or unavailable.")

        roles = self._extract_active_roles(user)
        if not roles:
            raise AuthorizationError("No active roles assigned to this account.")

        preserved_role = roles[0]
        if session_row.active_role:
            try:
                candidate_role = RoleCode(session_row.active_role)
                if candidate_role in roles:
                    preserved_role = candidate_role
            except ValueError:
                pass

        session_row.revoked_at = now
        tokens = await self._issue_tokens(
            user=user,
            roles=roles,
            active_role=preserved_role,
            device_info=session_row.device_info,
            ip_address=ip_address,
        )
        await self.db.commit()
        return tokens

    async def logout(
        self,
        principal: CurrentPrincipal,
        payload: LogoutRequest,
        *,
        ip_address: str | None = None,
    ) -> MessageResponse:
        now = utc_now()
        if payload.revoke_all_sessions or payload.refresh_token is None:
            await self.repo.revoke_all_user_sessions(principal.user_id, revoked_at=now)
        else:
            session_row = await self.repo.get_session_by_hash(hash_token(payload.refresh_token))
            if session_row and session_row.user_id == principal.user_id and session_row.revoked_at is None:
                session_row.revoked_at = now

        await record_audit_log(
            self.db,
            actor_user_id=principal.user_id,
            actor_role=principal.active_role.value,
            action="USER_LOGOUT",
            resource_type="user",
            resource_id=str(principal.user_id),
            after_state={"revoke_all": payload.revoke_all_sessions},
            ip_address=ip_address,
        )
        await self.db.commit()
        return MessageResponse(message="Logged out successfully.")

    async def forgot_password(
        self, payload: ForgotPasswordRequest, *, ip_address: str | None = None
    ) -> MessageResponse:
        settings = get_settings()
        user = await self.repo.get_user_by_email_or_phone(payload.email)
        dev_token: str | None = None
        if user is not None and user.is_active:
            raw_token = generate_opaque_token(32)
            prt = PasswordResetToken(
                user_id=user.id,
                token_hash=hash_token(raw_token),
                expires_at=utc_now() + timedelta(minutes=settings.password_reset_expire_minutes),
            )
            await self.repo.create_password_reset_token(prt)
            await record_audit_log(
                self.db,
                actor_user_id=user.id,
                actor_role=None,
                action="PASSWORD_RESET_REQUESTED",
                resource_type="user",
                resource_id=str(user.id),
                ip_address=ip_address,
            )
            await self.db.commit()
            if settings.app_env.lower() in {"development", "test"}:
                dev_token = raw_token

        return MessageResponse(
            message="If an account matches that email, password reset instructions have been issued.",
            dev_reset_token=dev_token,
        )

    async def reset_password(
        self, payload: ResetPasswordRequest, *, ip_address: str | None = None
    ) -> MessageResponse:
        prt = await self.repo.get_password_reset_by_hash(hash_token(payload.token))
        now = utc_now()
        if prt is None or prt.used_at is not None or _ensure_aware_utc(prt.expires_at) <= now:
            raise AuthenticationError("Invalid or expired password reset token.")

        user = await self.repo.get_user_by_id(prt.user_id)
        if user is None or not user.is_active:
            raise AuthenticationError("User account is unavailable.")

        prt.used_at = now
        user.password_hash = hash_password(payload.new_password)
        await self.repo.revoke_all_user_sessions(user.id, revoked_at=now)
        await record_audit_log(
            self.db,
            actor_user_id=user.id,
            actor_role=None,
            action="PASSWORD_RESET_COMPLETED",
            resource_type="user",
            resource_id=str(user.id),
            ip_address=ip_address,
        )
        await self.db.commit()
        return MessageResponse(message="Password updated successfully. Please sign in again.")

    async def get_me(self, principal: CurrentPrincipal) -> UserSummary:
        user = await self.repo.get_user_by_id(principal.user_id)
        if user is None:
            raise AuthenticationError("User not found.")
        role_status = await self._resolve_role_verification_status(
            principal.user_id, principal.active_role
        )
        return UserSummary(
            id=user.id,
            email=user.email,
            phone=user.phone,
            full_name=user.full_name,
            roles=list(principal.roles),
            active_role=principal.active_role,
            is_active=user.is_active,
            is_verified=user.is_verified,
            role_verification_status=role_status,
            last_login_at=user.last_login_at,
        )

    async def switch_role(
        self,
        principal: CurrentPrincipal,
        payload: SwitchRoleRequest,
        *,
        ip_address: str | None = None,
    ) -> AuthTokenResponse:
        if payload.role not in principal.roles:
            raise AuthorizationError(f"User does not hold role {payload.role.value}.")
        user = await self.repo.get_user_by_id(principal.user_id)
        if user is None:
            raise AuthenticationError("User not found.")
        await record_audit_log(
            self.db,
            actor_user_id=principal.user_id,
            actor_role=payload.role.value,
            action="ROLE_SWITCHED",
            resource_type="user",
            resource_id=str(principal.user_id),
            before_state={"active_role": principal.active_role.value},
            after_state={"active_role": payload.role.value},
            ip_address=ip_address,
        )
        tokens = await self._issue_tokens(
            user=user,
            roles=list(principal.roles),
            active_role=payload.role,
            ip_address=ip_address,
        )
        await self.db.commit()
        return tokens
