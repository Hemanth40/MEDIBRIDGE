"""Database queries for categories and medicines."""

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.medicines.models import Category, Medicine, MedicineIngredient


class MedicineRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_categories(self, *, active_only: bool = True) -> list[Category]:
        stmt = select(Category).order_by(Category.sort_order, Category.name)
        if active_only:
            stmt = stmt.where(Category.is_active.is_(True))
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_category(self, category_id: uuid.UUID) -> Category | None:
        return (
            await self.db.execute(select(Category).where(Category.id == category_id))
        ).scalar_one_or_none()

    async def get_category_by_slug_or_name(
        self, *, slug: str, name: str
    ) -> Category | None:
        stmt = select(Category).where(or_(Category.slug == slug, Category.name == name))
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_medicine(self, medicine_id: uuid.UUID) -> Medicine | None:
        await self.db.flush()
        stmt = (
            select(Medicine)
            .options(
                selectinload(Medicine.category),
                selectinload(Medicine.ingredients),
                selectinload(Medicine.images),
            )
            .where(Medicine.id == medicine_id)
            .execution_options(populate_existing=True)
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_medicine_by_sku(self, sku: str) -> Medicine | None:
        stmt = select(Medicine).where(Medicine.sku == sku)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def search_medicines(
        self,
        *,
        q: str | None = None,
        category_id: uuid.UUID | None = None,
        dosage_form: str | None = None,
        strength: str | None = None,
        rx_required: bool | None = None,
        active_only: bool = True,
        page: int = 1,
        limit: int = 20,
    ) -> tuple[list[Medicine], int]:
        filters = []
        if active_only:
            filters.append(Medicine.is_active.is_(True))
        if category_id is not None:
            filters.append(Medicine.category_id == category_id)
        if dosage_form:
            filters.append(Medicine.dosage_form == dosage_form.upper())
        if strength:
            filters.append(Medicine.strength.ilike(f"%{strength.strip()}%"))
        if rx_required is not None:
            filters.append(Medicine.rx_required.is_(rx_required))
        if q and q.strip():
            pattern = f"%{q.strip()}%"
            ing_match = select(MedicineIngredient.medicine_id).where(
                MedicineIngredient.ingredient_name.ilike(pattern)
            )
            filters.append(
                or_(
                    Medicine.brand_name.ilike(pattern),
                    Medicine.generic_name.ilike(pattern),
                    Medicine.sku.ilike(pattern),
                    Medicine.id.in_(ing_match),
                )
            )

        count_stmt = select(func.count(Medicine.id))
        if filters:
            count_stmt = count_stmt.where(*filters)
        total = int((await self.db.execute(count_stmt)).scalar_one())

        stmt = (
            select(Medicine)
            .options(
                selectinload(Medicine.category),
                selectinload(Medicine.ingredients),
                selectinload(Medicine.images),
            )
            .order_by(Medicine.brand_name, Medicine.strength)
            .offset((page - 1) * limit)
            .limit(limit)
        )
        if filters:
            stmt = stmt.where(*filters)
        rows = list((await self.db.execute(stmt)).scalars().all())
        return rows, total

    async def suggest_medicines(self, q: str, *, limit: int = 8) -> list[Medicine]:
        pattern = f"%{q.strip()}%"
        ing_match = select(MedicineIngredient.medicine_id).where(
            MedicineIngredient.ingredient_name.ilike(pattern)
        )
        stmt = (
            select(Medicine)
            .where(
                Medicine.is_active.is_(True),
                or_(
                    Medicine.brand_name.ilike(pattern),
                    Medicine.generic_name.ilike(pattern),
                    Medicine.id.in_(ing_match),
                ),
            )
            .order_by(Medicine.brand_name)
            .limit(limit)
        )
        return list((await self.db.execute(stmt)).scalars().all())
