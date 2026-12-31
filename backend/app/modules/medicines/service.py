"""Service layer for medicine categories and catalogue discovery/CRUD."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_log
from app.core.database import utc_now
from app.core.exceptions import ConflictError, NotFoundError
from app.core.permissions import CurrentPrincipal
from app.modules.inventory.repository import InventoryRepository
from app.modules.medicines.models import (
    Category,
    Medicine,
    MedicineImage,
    MedicineIngredient,
)
from app.modules.medicines.repository import MedicineRepository
from app.modules.medicines.schemas import (
    CategoryCreate,
    CategoryOut,
    CategoryUpdate,
    MedicineCreate,
    MedicineImageOut,
    MedicineIngredientOut,
    MedicineListResponse,
    MedicineOut,
    MedicineSuggestionOut,
    MedicineUpdate,
)


def _to_medicine_out(med: Medicine, *, hub_qty: int = 0) -> MedicineOut:
    status_str = (
        "DISCONTINUED"
        if not med.is_active
        else ("IN_STOCK" if hub_qty > 0 else "OUT_OF_HUB_STOCK")
    )
    return MedicineOut(
        id=med.id,
        category_id=med.category_id,
        category_name=med.category.name if med.category else None,
        sku=med.sku,
        brand_name=med.brand_name,
        generic_name=med.generic_name,
        strength=med.strength,
        dosage_form=med.dosage_form,
        pack_size=med.pack_size,
        manufacturer=med.manufacturer,
        description=med.description,
        storage_instructions=med.storage_instructions,
        mrp=med.mrp,
        selling_price=med.selling_price,
        rx_required=med.rx_required,
        schedule_class=med.schedule_class,
        is_active=med.is_active,
        hub_available_quantity=hub_qty,
        in_stock=hub_qty > 0,
        availability_status=status_str,
        ingredients=[MedicineIngredientOut.model_validate(i) for i in med.ingredients],
        images=[MedicineImageOut.model_validate(img) for img in med.images],
        created_at=med.created_at,
        updated_at=med.updated_at,
    )


class MedicineService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = MedicineRepository(db)
        self.inv_repo = InventoryRepository(db)

    async def list_categories(self, *, active_only: bool = True) -> list[CategoryOut]:
        cats = await self.repo.list_categories(active_only=active_only)
        return [CategoryOut.model_validate(c) for c in cats]

    async def create_category(
        self, admin: CurrentPrincipal, payload: CategoryCreate
    ) -> CategoryOut:
        dup = await self.repo.get_category_by_slug_or_name(
            slug=payload.slug.lower(), name=payload.name.strip()
        )
        if dup is not None:
            raise ConflictError("A category with this name or slug already exists.")

        cat = Category(
            name=payload.name.strip(),
            slug=payload.slug.lower(),
            description=payload.description.strip() if payload.description else None,
            icon_name=payload.icon_name,
            sort_order=payload.sort_order,
            is_active=True,
        )
        self.db.add(cat)
        await self.db.flush()
        await record_audit_log(
            self.db,
            actor_user_id=admin.user_id,
            actor_role=admin.active_role.value,
            action="CATEGORY_CREATED",
            resource_type="category",
            resource_id=str(cat.id),
            after_state={"name": cat.name, "slug": cat.slug},
        )
        await self.db.commit()
        await self.db.refresh(cat)
        return CategoryOut.model_validate(cat)

    async def update_category(
        self,
        admin: CurrentPrincipal,
        category_id: uuid.UUID,
        payload: CategoryUpdate,
    ) -> CategoryOut:
        cat = await self.repo.get_category(category_id)
        if cat is None:
            raise NotFoundError("Category not found.")

        for field in ("name", "description", "icon_name", "sort_order", "is_active"):
            val = getattr(payload, field)
            if val is not None:
                setattr(cat, field, val.strip() if isinstance(val, str) else val)

        await record_audit_log(
            self.db,
            actor_user_id=admin.user_id,
            actor_role=admin.active_role.value,
            action="CATEGORY_UPDATED",
            resource_type="category",
            resource_id=str(cat.id),
        )
        await self.db.commit()
        await self.db.refresh(cat)
        return CategoryOut.model_validate(cat)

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
    ) -> MedicineListResponse:
        rows, total = await self.repo.search_medicines(
            q=q,
            category_id=category_id,
            dosage_form=dosage_form,
            strength=strength,
            rx_required=rx_required,
            active_only=active_only,
            page=page,
            limit=limit,
        )
        avail_map = await self.inv_repo.get_hub_available_map(
            [m.id for m in rows], today=utc_now().date()
        )
        return MedicineListResponse(
            items=[_to_medicine_out(m, hub_qty=avail_map.get(m.id, 0)) for m in rows],
            total=total,
            page=page,
            limit=limit,
        )

    async def suggest_medicines(self, q: str) -> list[MedicineSuggestionOut]:
        if len(q.strip()) < 1:
            return []
        rows = await self.repo.suggest_medicines(q)
        return [
            MedicineSuggestionOut(
                id=m.id,
                brand_name=m.brand_name,
                generic_name=m.generic_name,
                strength=m.strength,
                dosage_form=m.dosage_form,
                rx_required=m.rx_required,
                selling_price=m.selling_price,
            )
            for m in rows
        ]

    async def get_medicine(self, medicine_id: uuid.UUID) -> MedicineOut:
        med = await self.repo.get_medicine(medicine_id)
        if med is None:
            raise NotFoundError("Medicine not found.")
        avail_map = await self.inv_repo.get_hub_available_map(
            [med.id], today=utc_now().date()
        )
        return _to_medicine_out(med, hub_qty=avail_map.get(med.id, 0))

    async def create_medicine(
        self, admin: CurrentPrincipal, payload: MedicineCreate
    ) -> MedicineOut:
        category = await self.repo.get_category(payload.category_id)
        if category is None:
            raise NotFoundError("Medicine category not found.")

        sku_norm = payload.sku.strip().upper()
        if await self.repo.get_medicine_by_sku(sku_norm) is not None:
            raise ConflictError(f"Medicine with SKU {sku_norm} already exists.")

        med = Medicine(
            category_id=category.id,
            sku=sku_norm,
            brand_name=payload.brand_name.strip(),
            generic_name=payload.generic_name.strip(),
            strength=payload.strength.strip(),
            dosage_form=payload.dosage_form,
            pack_size=payload.pack_size.strip(),
            manufacturer=payload.manufacturer.strip(),
            description=payload.description.strip() if payload.description else None,
            storage_instructions=(
                payload.storage_instructions.strip()
                if payload.storage_instructions
                else None
            ),
            mrp=payload.mrp,
            selling_price=payload.selling_price,
            rx_required=payload.rx_required,
            schedule_class=payload.schedule_class,
            is_active=True,
        )
        for ing in payload.ingredients:
            med.ingredients.append(
                MedicineIngredient(
                    ingredient_name=ing.ingredient_name.strip(),
                    strength_value=ing.strength_value.strip(),
                    is_primary=ing.is_primary,
                )
            )
        for img in payload.images:
            med.images.append(
                MedicineImage(
                    image_url=img.image_url.strip(),
                    alt_text=img.alt_text.strip() if img.alt_text else None,
                    is_primary=img.is_primary,
                    sort_order=img.sort_order,
                )
            )

        self.db.add(med)
        await self.db.flush()
        await record_audit_log(
            self.db,
            actor_user_id=admin.user_id,
            actor_role=admin.active_role.value,
            action="MEDICINE_CREATED",
            resource_type="medicine",
            resource_id=str(med.id),
            after_state={
                "sku": med.sku,
                "brand_name": med.brand_name,
                "rx_required": med.rx_required,
            },
        )
        await self.db.commit()
        created = await self.repo.get_medicine(med.id)
        return _to_medicine_out(created or med)

    async def update_medicine(
        self,
        admin: CurrentPrincipal,
        medicine_id: uuid.UUID,
        payload: MedicineUpdate,
    ) -> MedicineOut:
        med = await self.repo.get_medicine(medicine_id)
        if med is None:
            raise NotFoundError("Medicine not found.")

        if payload.category_id is not None:
            cat = await self.repo.get_category(payload.category_id)
            if cat is None:
                raise NotFoundError("Target category not found.")
            med.category_id = cat.id

        for field in (
            "brand_name",
            "generic_name",
            "strength",
            "dosage_form",
            "pack_size",
            "manufacturer",
            "description",
            "storage_instructions",
            "mrp",
            "selling_price",
            "rx_required",
            "schedule_class",
            "is_active",
        ):
            val = getattr(payload, field)
            if val is not None:
                setattr(med, field, val.strip() if isinstance(val, str) else val)

        if med.selling_price > med.mrp:
            raise ConflictError("selling_price cannot exceed mrp.")
        if med.schedule_class in {"H", "H1", "X"} and not med.rx_required:
            if payload.schedule_class is not None and payload.rx_required is None:
                med.rx_required = True
            else:
                raise ConflictError("Schedule H/H1/X medicines must set rx_required=True.")

        if payload.ingredients is not None:
            med.ingredients.clear()
            for ing in payload.ingredients:
                med.ingredients.append(
                    MedicineIngredient(
                        ingredient_name=ing.ingredient_name.strip(),
                        strength_value=ing.strength_value.strip(),
                        is_primary=ing.is_primary,
                    )
                )

        if payload.images is not None:
            med.images.clear()
            for img in payload.images:
                med.images.append(
                    MedicineImage(
                        image_url=img.image_url.strip(),
                        alt_text=img.alt_text.strip() if img.alt_text else None,
                        is_primary=img.is_primary,
                        sort_order=img.sort_order,
                    )
                )

        await record_audit_log(
            self.db,
            actor_user_id=admin.user_id,
            actor_role=admin.active_role.value,
            action="MEDICINE_UPDATED",
            resource_type="medicine",
            resource_id=str(med.id),
        )
        await self.db.commit()
        updated = await self.repo.get_medicine(med.id)
        return _to_medicine_out(updated or med)
