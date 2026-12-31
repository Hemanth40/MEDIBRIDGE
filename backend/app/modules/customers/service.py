"""Business logic for customer profile and multi-address management."""

import uuid

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit import record_audit_log
from app.core.exceptions import NotFoundError
from app.core.permissions import CurrentPrincipal, RoleCode
from app.modules.auth.models import Role, User, UserRole
from app.modules.customers.models import CustomerAddress, CustomerProfile
from app.modules.customers.repository import CustomerRepository
from app.modules.customers.schemas import (
    AddressCreate,
    AddressOut,
    AddressUpdate,
    AdminCustomerOut,
    CustomerProfileOut,
    CustomerProfileUpdate,
)
from app.modules.orders.models import Order


class CustomerService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = CustomerRepository(db)

    async def _ensure_profile(self, user_id: uuid.UUID) -> tuple[CustomerProfile, bool]:
        profile = await self.repo.get_profile_by_user_id(user_id)
        if profile is None:
            profile = CustomerProfile(user_id=user_id)
            self.db.add(profile)
            await self.db.flush()
            return profile, True
        return profile, False

    async def get_profile(self, principal: CurrentPrincipal) -> CustomerProfileOut:
        profile, created = await self._ensure_profile(principal.user_id)
        if created:
            await self.db.commit()
        return CustomerProfileOut(
            id=profile.id,
            user_id=principal.user_id,
            email=principal.email,
            phone=principal.phone,
            full_name=principal.full_name,
            date_of_birth=profile.date_of_birth,
            blood_group=profile.blood_group,
            allergies_notes=profile.allergies_notes,
            preferred_theme=profile.preferred_theme,
            updated_at=profile.updated_at,
        )

    async def update_profile(
        self, principal: CurrentPrincipal, payload: CustomerProfileUpdate
    ) -> CustomerProfileOut:
        profile, _created = await self._ensure_profile(principal.user_id)
        user = await self.repo.get_user_by_id(principal.user_id)
        if user is None:
            raise NotFoundError("User account not found.")

        if "full_name" in payload.model_fields_set and payload.full_name is not None:
            user.full_name = payload.full_name.strip()
        if "date_of_birth" in payload.model_fields_set:
            profile.date_of_birth = payload.date_of_birth
        if "blood_group" in payload.model_fields_set:
            cleaned_bg = payload.blood_group.strip() if payload.blood_group else ""
            profile.blood_group = cleaned_bg or None
        if "allergies_notes" in payload.model_fields_set:
            cleaned_notes = (
                payload.allergies_notes.strip() if payload.allergies_notes else ""
            )
            profile.allergies_notes = cleaned_notes or None
        if "preferred_theme" in payload.model_fields_set and payload.preferred_theme is not None:
            profile.preferred_theme = payload.preferred_theme

        await record_audit_log(
            self.db,
            actor_user_id=principal.user_id,
            actor_role=principal.active_role.value,
            action="CUSTOMER_PROFILE_UPDATED",
            resource_type="customer_profile",
            resource_id=str(profile.id),
        )
        await self.db.commit()
        await self.db.refresh(profile)
        return CustomerProfileOut(
            id=profile.id,
            user_id=user.id,
            email=user.email,
            phone=user.phone,
            full_name=user.full_name,
            date_of_birth=profile.date_of_birth,
            blood_group=profile.blood_group,
            allergies_notes=profile.allergies_notes,
            preferred_theme=profile.preferred_theme,
            updated_at=profile.updated_at,
        )

    async def list_addresses(self, principal: CurrentPrincipal) -> list[AddressOut]:
        profile, created = await self._ensure_profile(principal.user_id)
        if created:
            await self.db.commit()
        rows = await self.repo.list_addresses(profile.id)
        return [AddressOut.model_validate(row) for row in rows]

    async def create_address(
        self, principal: CurrentPrincipal, payload: AddressCreate
    ) -> AddressOut:
        profile, _created = await self._ensure_profile(principal.user_id)
        existing = await self.repo.list_addresses(profile.id)
        make_default = payload.is_default or len(existing) == 0
        if make_default and existing:
            await self.repo.clear_default_address(profile.id)

        address = CustomerAddress(
            customer_id=profile.id,
            label=payload.label.strip(),
            recipient_name=payload.recipient_name.strip(),
            recipient_phone=payload.recipient_phone,
            address_line1=payload.address_line1.strip(),
            address_line2=payload.address_line2.strip() if payload.address_line2 else None,
            landmark=payload.landmark.strip() if payload.landmark else None,
            city=payload.city.strip(),
            state=payload.state.strip(),
            postal_code=payload.postal_code.strip(),
            country=payload.country.strip(),
            latitude=payload.latitude,
            longitude=payload.longitude,
            is_default=make_default,
        )
        self.db.add(address)
        await self.db.commit()
        await self.db.refresh(address)
        return AddressOut.model_validate(address)

    async def update_address(
        self,
        principal: CurrentPrincipal,
        address_id: uuid.UUID,
        payload: AddressUpdate,
    ) -> AddressOut:
        profile, _created = await self._ensure_profile(principal.user_id)
        address = await self.repo.get_address(profile.id, address_id)
        if address is None:
            raise NotFoundError("Delivery address not found.")

        if payload.is_default is True and not address.is_default:
            await self.repo.clear_default_address(profile.id)

        nullable_text = {"address_line2", "landmark"}
        nullable_fields = {"address_line2", "landmark", "latitude", "longitude"}
        for field in (
            "label",
            "recipient_name",
            "recipient_phone",
            "address_line1",
            "address_line2",
            "landmark",
            "city",
            "state",
            "postal_code",
            "country",
            "latitude",
            "longitude",
            "is_default",
        ):
            if field not in payload.model_fields_set:
                continue
            val = getattr(payload, field)
            if val is None:
                if field in nullable_fields:
                    setattr(address, field, None)
                continue
            if isinstance(val, str):
                cleaned = val.strip()
                setattr(
                    address,
                    field,
                    None if field in nullable_text and cleaned == "" else cleaned,
                )
            else:
                setattr(address, field, val)

        await self.db.commit()
        await self.db.refresh(address)
        return AddressOut.model_validate(address)

    async def set_default_address(
        self, principal: CurrentPrincipal, address_id: uuid.UUID
    ) -> AddressOut:
        profile, _created = await self._ensure_profile(principal.user_id)
        address = await self.repo.get_address(profile.id, address_id)
        if address is None:
            raise NotFoundError("Delivery address not found.")

        await self.repo.clear_default_address(profile.id)
        address.is_default = True
        await self.db.commit()
        await self.db.refresh(address)
        return AddressOut.model_validate(address)

    async def delete_address(
        self, principal: CurrentPrincipal, address_id: uuid.UUID
    ) -> None:
        profile, _created = await self._ensure_profile(principal.user_id)
        address = await self.repo.get_address(profile.id, address_id)
        if address is None:
            raise NotFoundError("Delivery address not found.")

        was_default = address.is_default
        await self.db.delete(address)
        await self.db.flush()
        if was_default:
            remaining = await self.repo.list_addresses(profile.id)
            if remaining:
                remaining[0].is_default = True
        await self.db.commit()

    async def list_customers_for_admin(self) -> list[AdminCustomerOut]:
        stmt = (
            select(User)
            .join(UserRole, UserRole.user_id == User.id)
            .join(Role, Role.id == UserRole.role_id)
            .where(
                Role.code == RoleCode.CUSTOMER.value,
                UserRole.is_active.is_(True),
            )
            .order_by(desc(User.created_at))
        )
        users = list((await self.db.execute(stmt)).scalars().all())
        if not users:
            return []

        user_ids = [u.id for u in users]
        profiles = list(
            (
                await self.db.execute(
                    select(CustomerProfile)
                    .options(selectinload(CustomerProfile.addresses))
                    .where(CustomerProfile.user_id.in_(user_ids))
                )
            )
            .scalars()
            .all()
        )
        prof_by_uid = {p.user_id: p for p in profiles}
        prof_ids = [p.id for p in profiles]

        order_counts: dict[uuid.UUID, int] = {}
        if prof_ids:
            cnt_rows = (
                await self.db.execute(
                    select(Order.customer_id, func.count(Order.id))
                    .where(Order.customer_id.in_(prof_ids))
                    .group_by(Order.customer_id)
                )
            ).all()
            order_counts = {cid: int(cnt) for cid, cnt in cnt_rows}

        out: list[AdminCustomerOut] = []
        for u in users:
            prof = prof_by_uid.get(u.id)
            addrs = prof.addresses if prof else []
            default_addr = next((a for a in addrs if a.is_default), addrs[0] if addrs else None)
            out.append(
                AdminCustomerOut(
                    id=u.id,
                    customer_profile_id=prof.id if prof else None,
                    full_name=u.full_name,
                    email=u.email,
                    phone=u.phone,
                    is_active=u.is_active,
                    is_verified=u.is_verified,
                    default_city=default_addr.city if default_addr else None,
                    default_address_line=default_addr.address_line1 if default_addr else None,
                    default_postal_code=default_addr.postal_code if default_addr else None,
                    address_count=len(addrs),
                    order_count=order_counts.get(prof.id, 0) if prof else 0,
                    last_login_at=u.last_login_at,
                    created_at=u.created_at,
                )
            )
        return out

    async def set_customer_active_status(
        self,
        admin: CurrentPrincipal,
        user_id: uuid.UUID,
        *,
        is_active: bool,
        reason: str | None = None,
    ) -> AdminCustomerOut:
        user = (
            await self.db.execute(
                select(User)
                .join(UserRole, UserRole.user_id == User.id)
                .join(Role, Role.id == UserRole.role_id)
                .where(
                    User.id == user_id,
                    Role.code == RoleCode.CUSTOMER.value,
                    UserRole.is_active.is_(True),
                )
            )
        ).scalar_one_or_none()
        if user is None:
            raise NotFoundError("Customer account not found.")

        before = {"is_active": user.is_active}
        user.is_active = is_active
        await record_audit_log(
            self.db,
            actor_user_id=admin.user_id,
            actor_role=admin.active_role.value,
            action="CUSTOMER_STATUS_UPDATED",
            resource_type="user",
            resource_id=str(user.id),
            before_state=before,
            after_state={"is_active": is_active, "reason": reason},
        )
        await self.db.commit()
        customers = await self.list_customers_for_admin()
        for item in customers:
            if item.id == user_id:
                return item
        raise NotFoundError("Customer account not found.")
