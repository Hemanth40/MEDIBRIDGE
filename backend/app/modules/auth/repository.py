"""Database access methods for authentication, roles, sessions, and resets."""

from datetime import datetime
import uuid

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import utc_now
from app.modules.auth.models import (
    AuthSession,
    PasswordResetToken,
    PharmacistProfile,
    Role,
    User,
    UserRole,
)

CANONICAL_ROLES: list[tuple[str, str, str]] = [
    ("CUSTOMER", "Customer", "Orders medicines, uploads prescriptions, tracks deliveries."),
    (
        "ADMIN_PHARMACIST",
        "Admin / Pharmacist",
        "Central administrator and authorized clinical pharmacist.",
    ),
    (
        "PARTNER_PHARMACY",
        "Partner Pharmacy",
        "Verified external pharmacy fulfilling direct sourcing requests.",
    ),
    (
        "DELIVERY_PARTNER",
        "Delivery Partner",
        "Courier handling Hub and Partner pickups and OTP-verified deliveries.",
    ),
]


class AuthRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def ensure_roles_seeded(self) -> dict[str, Role]:
        existing = (await self.db.execute(select(Role))).scalars().all()
        by_code = {role.code: role for role in existing}
        created = False
        for code, name, description in CANONICAL_ROLES:
            if code not in by_code:
                role = Role(code=code, name=name, description=description)
                self.db.add(role)
                by_code[code] = role
                created = True
        if created:
            await self.db.flush()
        return by_code

    async def get_user_by_id(self, user_id: uuid.UUID) -> User | None:
        stmt = (
            select(User)
            .options(selectinload(User.user_roles).selectinload(UserRole.role))
            .where(User.id == user_id)
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_user_by_email_or_phone(self, identifier: str) -> User | None:
        norm = identifier.strip().lower()
        cleaned_phone = identifier.strip().replace(" ", "").replace("-", "")
        stmt = (
            select(User)
            .options(selectinload(User.user_roles).selectinload(UserRole.role))
            .where(or_(User.email == norm, User.phone == cleaned_phone))
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def exists_email_or_phone(self, email: str, phone: str) -> bool:
        stmt = select(User.id).where(or_(User.email == email.lower(), User.phone == phone))
        return (await self.db.execute(stmt)).first() is not None

    async def create_user(self, user: User) -> User:
        self.db.add(user)
        await self.db.flush()
        return user

    async def assign_role(
        self,
        *,
        user_id: uuid.UUID,
        role_id: uuid.UUID,
        assigned_by: uuid.UUID | None = None,
    ) -> UserRole:
        ur = UserRole(user_id=user_id, role_id=role_id, assigned_by=assigned_by, is_active=True)
        self.db.add(ur)
        await self.db.flush()
        return ur

    async def create_session(self, session_obj: AuthSession) -> AuthSession:
        self.db.add(session_obj)
        await self.db.flush()
        return session_obj

    async def get_session_by_hash(self, token_hash: str) -> AuthSession | None:
        stmt = select(AuthSession).where(AuthSession.refresh_token_hash == token_hash)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def revoke_all_user_sessions(
        self, user_id: uuid.UUID, *, revoked_at: datetime | None = None
    ) -> None:
        ts = revoked_at or utc_now()
        stmt = (
            update(AuthSession)
            .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=ts)
        )
        await self.db.execute(stmt)

    async def create_password_reset_token(self, reset_token: PasswordResetToken) -> PasswordResetToken:
        self.db.add(reset_token)
        await self.db.flush()
        return reset_token

    async def get_password_reset_by_hash(self, token_hash: str) -> PasswordResetToken | None:
        stmt = select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def create_pharmacist_profile(self, profile: PharmacistProfile) -> PharmacistProfile:
        self.db.add(profile)
        await self.db.flush()
        return profile
