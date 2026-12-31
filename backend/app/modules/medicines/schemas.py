"""Pydantic schemas for medicine categories, discovery, and admin catalogue CRUD."""

from datetime import datetime
from decimal import Decimal
import uuid

from pydantic import BaseModel, Field, model_validator


class CategoryCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9-]+$")
    description: str | None = Field(default=None, max_length=500)
    icon_name: str | None = Field(default=None, max_length=64)
    sort_order: int = Field(default=0, ge=0, le=10000)


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    icon_name: str | None = Field(default=None, max_length=64)
    sort_order: int | None = Field(default=None, ge=0, le=10000)
    is_active: bool | None = None


class CategoryOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    description: str | None
    icon_name: str | None
    sort_order: int
    is_active: bool

    model_config = {"from_attributes": True}


class MedicineIngredientIn(BaseModel):
    ingredient_name: str = Field(min_length=2, max_length=160)
    strength_value: str = Field(min_length=1, max_length=64)
    is_primary: bool = True


class MedicineIngredientOut(BaseModel):
    id: uuid.UUID
    ingredient_name: str
    strength_value: str
    is_primary: bool

    model_config = {"from_attributes": True}


class MedicineImageIn(BaseModel):
    image_url: str = Field(min_length=4, max_length=2000)
    alt_text: str | None = Field(default=None, max_length=160)
    is_primary: bool = False
    sort_order: int = Field(default=0, ge=0, le=100)


class MedicineImageOut(BaseModel):
    id: uuid.UUID
    image_url: str
    alt_text: str | None
    is_primary: bool
    sort_order: int

    model_config = {"from_attributes": True}


class MedicineCreate(BaseModel):
    category_id: uuid.UUID
    sku: str = Field(min_length=2, max_length=64)
    brand_name: str = Field(min_length=2, max_length=180)
    generic_name: str = Field(min_length=2, max_length=180)
    strength: str = Field(min_length=1, max_length=64)
    dosage_form: str = Field(
        pattern=r"^(TABLET|CAPSULE|SYRUP|INJECTION|INHALER|CREAM|DROPS|POWDER|OINTMENT|GEL)$"
    )
    pack_size: str = Field(min_length=2, max_length=64)
    manufacturer: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    storage_instructions: str | None = Field(default=None, max_length=255)
    mrp: Decimal = Field(ge=Decimal("0"))
    selling_price: Decimal = Field(ge=Decimal("0"))
    rx_required: bool = False
    schedule_class: str = Field(default="OTC", pattern=r"^(OTC|H|H1|X)$")
    ingredients: list[MedicineIngredientIn] = Field(default_factory=list)
    images: list[MedicineImageIn] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_prices_and_schedule(self) -> "MedicineCreate":
        if self.selling_price > self.mrp:
            raise ValueError("selling_price cannot exceed mrp.")
        if self.schedule_class in {"H", "H1", "X"} and not self.rx_required:
            raise ValueError("Schedule H/H1/X medicines must set rx_required=True.")
        return self


class MedicineUpdate(BaseModel):
    category_id: uuid.UUID | None = None
    brand_name: str | None = Field(default=None, min_length=2, max_length=180)
    generic_name: str | None = Field(default=None, min_length=2, max_length=180)
    strength: str | None = Field(default=None, min_length=1, max_length=64)
    dosage_form: str | None = Field(
        default=None,
        pattern=r"^(TABLET|CAPSULE|SYRUP|INJECTION|INHALER|CREAM|DROPS|POWDER|OINTMENT|GEL)$",
    )
    pack_size: str | None = Field(default=None, min_length=2, max_length=64)
    manufacturer: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    storage_instructions: str | None = Field(default=None, max_length=255)
    mrp: Decimal | None = Field(default=None, ge=Decimal("0"))
    selling_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    rx_required: bool | None = None
    schedule_class: str | None = Field(default=None, pattern=r"^(OTC|H|H1|X)$")
    is_active: bool | None = None
    ingredients: list[MedicineIngredientIn] | None = None
    images: list[MedicineImageIn] | None = None

    @model_validator(mode="after")
    def validate_update_invariants(self) -> "MedicineUpdate":
        if (
            self.selling_price is not None
            and self.mrp is not None
            and self.selling_price > self.mrp
        ):
            raise ValueError("selling_price cannot exceed mrp.")
        if self.schedule_class in {"H", "H1", "X"} and self.rx_required is False:
            raise ValueError("Schedule H/H1/X medicines must set rx_required=True.")
        return self


class MedicineOut(BaseModel):
    id: uuid.UUID
    category_id: uuid.UUID
    category_name: str | None = None
    sku: str
    brand_name: str
    generic_name: str
    strength: str
    dosage_form: str
    pack_size: str
    manufacturer: str
    description: str | None
    storage_instructions: str | None
    mrp: Decimal
    selling_price: Decimal
    rx_required: bool
    schedule_class: str
    is_active: bool
    hub_available_quantity: int = 0
    in_stock: bool = False
    availability_status: str = "OUT_OF_HUB_STOCK"
    ingredients: list[MedicineIngredientOut] = Field(default_factory=list)
    images: list[MedicineImageOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class MedicineListResponse(BaseModel):
    items: list[MedicineOut]
    total: int
    page: int
    limit: int


class MedicineSuggestionOut(BaseModel):
    id: uuid.UUID
    brand_name: str
    generic_name: str
    strength: str
    dosage_form: str
    rx_required: bool
    selling_price: Decimal
