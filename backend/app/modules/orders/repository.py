"""Repository queries for carts and orders."""

import uuid

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.customers.models import CustomerAddress, CustomerProfile
from app.modules.fulfilment.models import Fulfilment
from app.modules.medicines.models import Medicine
from app.modules.orders.models import Cart, CartItem, Order


class OrderRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_customer_profile(self, user_id: uuid.UUID) -> CustomerProfile | None:
        stmt = select(CustomerProfile).where(CustomerProfile.user_id == user_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_customer_address(
        self, customer_id: uuid.UUID, address_id: uuid.UUID
    ) -> CustomerAddress | None:
        stmt = select(CustomerAddress).where(
            CustomerAddress.id == address_id,
            CustomerAddress.customer_id == customer_id,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_or_create_cart(self, customer_id: uuid.UUID) -> Cart:
        stmt = (
            select(Cart)
            .options(selectinload(Cart.items))
            .where(Cart.customer_id == customer_id)
        )
        cart = (await self.db.execute(stmt)).scalar_one_or_none()
        if cart is None:
            cart = Cart(customer_id=customer_id)
            self.db.add(cart)
            await self.db.flush()
            cart = (await self.db.execute(stmt)).scalar_one()
        return cart

    async def get_cart_item(self, cart_id: uuid.UUID, item_id: uuid.UUID) -> CartItem | None:
        stmt = select(CartItem).where(CartItem.id == item_id, CartItem.cart_id == cart_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_medicine(self, medicine_id: uuid.UUID) -> Medicine | None:
        stmt = (
            select(Medicine)
            .options(selectinload(Medicine.images))
            .where(Medicine.id == medicine_id)
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_medicines_map(self, medicine_ids: list[uuid.UUID]) -> dict[uuid.UUID, Medicine]:
        if not medicine_ids:
            return {}
        stmt = (
            select(Medicine)
            .options(selectinload(Medicine.images))
            .where(Medicine.id.in_(medicine_ids))
        )
        rows = (await self.db.execute(stmt)).scalars().all()
        return {m.id: m for m in rows}

    async def list_customer_orders(self, customer_id: uuid.UUID) -> list[Order]:
        stmt = (
            select(Order)
            .options(
                selectinload(Order.items),
                selectinload(Order.fulfilments).selectinload(Fulfilment.items),
            )
            .where(Order.customer_id == customer_id)
            .order_by(desc(Order.created_at))
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def list_all_orders(self, *, status: str | None = None) -> list[Order]:
        stmt = (
            select(Order)
            .options(
                selectinload(Order.items),
                selectinload(Order.fulfilments).selectinload(Fulfilment.items),
            )
            .order_by(desc(Order.created_at))
        )
        if status:
            stmt = stmt.where(Order.status == status.upper())
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_order(self, order_id: uuid.UUID) -> Order | None:
        stmt = (
            select(Order)
            .options(
                selectinload(Order.items),
                selectinload(Order.fulfilments).selectinload(Fulfilment.items),
            )
            .where(Order.id == order_id)
            .execution_options(populate_existing=True)
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()
