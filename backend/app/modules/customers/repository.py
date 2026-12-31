"""Customer profile and address persistence helpers."""

import uuid

from sqlalchemy import desc, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import User
from app.modules.customers.models import CustomerAddress, CustomerProfile


class CustomerRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_profile_by_user_id(self, user_id: uuid.UUID) -> CustomerProfile | None:
        stmt = select(CustomerProfile).where(CustomerProfile.user_id == user_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_user_by_id(self, user_id: uuid.UUID) -> User | None:
        stmt = select(User).where(User.id == user_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def list_addresses(self, customer_id: uuid.UUID) -> list[CustomerAddress]:
        stmt = (
            select(CustomerAddress)
            .where(CustomerAddress.customer_id == customer_id)
            .order_by(desc(CustomerAddress.is_default), CustomerAddress.created_at)
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_address(
        self, customer_id: uuid.UUID, address_id: uuid.UUID
    ) -> CustomerAddress | None:
        stmt = select(CustomerAddress).where(
            CustomerAddress.id == address_id,
            CustomerAddress.customer_id == customer_id,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def clear_default_address(self, customer_id: uuid.UUID) -> None:
        stmt = (
            update(CustomerAddress)
            .where(CustomerAddress.customer_id == customer_id, CustomerAddress.is_default.is_(True))
            .values(is_default=False)
        )
        await self.db.execute(stmt)
        await self.db.flush()
