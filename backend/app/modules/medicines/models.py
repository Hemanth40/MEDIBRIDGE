"""Medicine categories, catalogue items, active ingredients, and product images."""

from datetime import datetime
from decimal import Decimal
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin, utc_now


class Category(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "categories"
    __table_args__ = (Index("ix_categories_active_sort", "is_active", "sort_order"),)

    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    icon_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False
    )

    medicines: Mapped[list["Medicine"]] = relationship(back_populates="category")


class Medicine(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "medicines"
    __table_args__ = (
        CheckConstraint(
            "mrp >= 0 AND selling_price >= 0 AND selling_price <= mrp",
            name="ck_medicines_price_bounds",
        ),
        Index("ix_medicines_brand", "brand_name"),
        Index("ix_medicines_generic", "generic_name"),
        Index("ix_medicines_form_strength", "dosage_form", "strength"),
        Index("ix_medicines_category_active", "category_id", "is_active"),
    )

    category_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False
    )
    sku: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    brand_name: Mapped[str] = mapped_column(String(180), nullable=False)
    generic_name: Mapped[str] = mapped_column(String(180), nullable=False)
    strength: Mapped[str] = mapped_column(String(64), nullable=False)
    dosage_form: Mapped[str] = mapped_column(String(64), nullable=False)
    pack_size: Mapped[str] = mapped_column(String(64), nullable=False)
    manufacturer: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    storage_instructions: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mrp: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    selling_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    rx_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    schedule_class: Mapped[str] = mapped_column(String(16), default="OTC", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    category: Mapped["Category"] = relationship(back_populates="medicines")
    ingredients: Mapped[list["MedicineIngredient"]] = relationship(
        back_populates="medicine",
        cascade="all, delete-orphan",
    )
    images: Mapped[list["MedicineImage"]] = relationship(
        back_populates="medicine",
        cascade="all, delete-orphan",
        order_by="MedicineImage.sort_order",
    )


class MedicineIngredient(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "medicine_ingredients"
    __table_args__ = (
        Index("ix_medicine_ingredients_med", "medicine_id"),
        Index("ix_medicine_ingredients_name", "ingredient_name"),
    )

    medicine_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("medicines.id", ondelete="CASCADE"), nullable=False
    )
    ingredient_name: Mapped[str] = mapped_column(String(160), nullable=False)
    strength_value: Mapped[str] = mapped_column(String(64), nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    medicine: Mapped["Medicine"] = relationship(back_populates="ingredients")


class MedicineImage(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "medicine_images"
    __table_args__ = (Index("ix_medicine_images_med", "medicine_id"),)

    medicine_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("medicines.id", ondelete="CASCADE"), nullable=False
    )
    image_url: Mapped[str] = mapped_column(Text, nullable=False)
    alt_text: Mapped[str | None] = mapped_column(String(160), nullable=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    medicine: Mapped["Medicine"] = relationship(back_populates="images")
