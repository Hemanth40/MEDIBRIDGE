"""Pydantic schemas for customer profiles and delivery addresses."""

from datetime import date, datetime
from decimal import Decimal
import re
import uuid

from pydantic import BaseModel, Field, field_validator

PHONE_REGEX = re.compile(r"^\+?[1-9]\d{7,14}$")


class CustomerProfileOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    email: str
    phone: str
    full_name: str
    date_of_birth: date | None
    blood_group: str | None
    allergies_notes: str | None
    preferred_theme: str
    updated_at: datetime


class CustomerProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    date_of_birth: date | None = None
    blood_group: str | None = Field(default=None, max_length=8)
    allergies_notes: str | None = Field(default=None, max_length=1000)
    preferred_theme: str | None = Field(default=None, pattern=r"^(dark|light)$")


class AddressCreate(BaseModel):
    label: str = Field(min_length=1, max_length=50)
    recipient_name: str = Field(min_length=2, max_length=120)
    recipient_phone: str = Field(min_length=8, max_length=20)
    address_line1: str = Field(min_length=4, max_length=255)
    address_line2: str | None = Field(default=None, max_length=255)
    landmark: str | None = Field(default=None, max_length=150)
    city: str = Field(min_length=2, max_length=100)
    state: str = Field(min_length=2, max_length=100)
    postal_code: str = Field(min_length=4, max_length=20)
    country: str = Field(default="India", min_length=2, max_length=60)
    latitude: Decimal | None = Field(default=None, ge=Decimal("-90"), le=Decimal("90"))
    longitude: Decimal | None = Field(default=None, ge=Decimal("-180"), le=Decimal("180"))
    is_default: bool = False

    @field_validator("recipient_phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        cleaned = value.strip().replace(" ", "").replace("-", "")
        if not PHONE_REGEX.match(cleaned):
            raise ValueError("Recipient phone must be a valid phone number.")
        return cleaned


class AddressUpdate(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=50)
    recipient_name: str | None = Field(default=None, min_length=2, max_length=120)
    recipient_phone: str | None = Field(default=None, min_length=8, max_length=20)
    address_line1: str | None = Field(default=None, min_length=4, max_length=255)
    address_line2: str | None = Field(default=None, max_length=255)
    landmark: str | None = Field(default=None, max_length=150)
    city: str | None = Field(default=None, min_length=2, max_length=100)
    state: str | None = Field(default=None, min_length=2, max_length=100)
    postal_code: str | None = Field(default=None, min_length=4, max_length=20)
    country: str | None = Field(default=None, min_length=2, max_length=60)
    latitude: Decimal | None = Field(default=None, ge=Decimal("-90"), le=Decimal("90"))
    longitude: Decimal | None = Field(default=None, ge=Decimal("-180"), le=Decimal("180"))
    is_default: bool | None = None

    @field_validator("recipient_phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().replace(" ", "").replace("-", "")
        if not PHONE_REGEX.match(cleaned):
            raise ValueError("Recipient phone must be a valid phone number.")
        return cleaned


class AddressOut(BaseModel):
    id: uuid.UUID
    customer_id: uuid.UUID
    label: str
    recipient_name: str
    recipient_phone: str
    address_line1: str
    address_line2: str | None
    landmark: str | None
    city: str
    state: str
    postal_code: str
    country: str
    latitude: Decimal | None
    longitude: Decimal | None
    is_default: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AdminCustomerOut(BaseModel):
    id: uuid.UUID
    customer_profile_id: uuid.UUID | None = None
    full_name: str
    email: str
    phone: str
    is_active: bool
    is_verified: bool
    default_city: str | None = None
    default_address_line: str | None = None
    default_postal_code: str | None = None
    address_count: int = 0
    order_count: int = 0
    last_login_at: datetime | None = None
    created_at: datetime


class AdminCustomerStatusUpdate(BaseModel):
    is_active: bool
    reason: str | None = Field(default=None, max_length=255)
