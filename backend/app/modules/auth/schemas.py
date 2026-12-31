"""Pydantic request and response schemas for authentication and RBAC."""

from datetime import datetime
from decimal import Decimal
import re
import uuid

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.core.permissions import RoleCode

PHONE_REGEX = re.compile(r"^\+?[1-9]\d{7,14}$")


class PartnerOnboardingInput(BaseModel):
    pharmacy_name: str = Field(min_length=2, max_length=180)
    legal_entity_name: str = Field(min_length=2, max_length=200)
    drug_license_number: str = Field(min_length=4, max_length=80)
    gst_number: str | None = Field(default=None, max_length=32)
    address_line1: str = Field(min_length=4, max_length=255)
    city: str = Field(min_length=2, max_length=100)
    state: str = Field(min_length=2, max_length=100)
    postal_code: str = Field(min_length=4, max_length=20)
    latitude: Decimal = Field(ge=Decimal("-90"), le=Decimal("90"))
    longitude: Decimal = Field(ge=Decimal("-180"), le=Decimal("180"))


class DeliveryOnboardingInput(BaseModel):
    vehicle_type: str = Field(pattern=r"^(BIKE|SCOOTER|EV|CAR)$")
    vehicle_registration: str = Field(min_length=4, max_length=32)
    driving_license_number: str = Field(min_length=5, max_length=64)


class RegisterRequest(BaseModel):
    email: EmailStr
    phone: str = Field(min_length=8, max_length=20)
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=128)
    role: RoleCode = RoleCode.CUSTOMER
    device_info: str | None = Field(default=None, max_length=255)
    partner_details: PartnerOnboardingInput | None = None
    delivery_details: DeliveryOnboardingInput | None = None

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        cleaned = value.strip().replace(" ", "").replace("-", "")
        if not PHONE_REGEX.match(cleaned):
            raise ValueError("Phone must be in valid international or 10+ digit format.")
        return cleaned

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, value: str) -> str:
        if not any(ch.isalpha() for ch in value) or not any(ch.isdigit() for ch in value):
            raise ValueError("Password must include at least one letter and one digit.")
        return value

    @model_validator(mode="after")
    def validate_role_specific_fields(self) -> "RegisterRequest":
        if self.role == RoleCode.ADMIN_PHARMACIST:
            raise ValueError("Admin / Pharmacist accounts cannot be self-registered.")
        if self.role == RoleCode.PARTNER_PHARMACY and self.partner_details is None:
            raise ValueError("partner_details is required when registering as PARTNER_PHARMACY.")
        if self.role == RoleCode.DELIVERY_PARTNER and self.delivery_details is None:
            raise ValueError("delivery_details is required when registering as DELIVERY_PARTNER.")
        return self


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)
    preferred_role: RoleCode | None = None
    device_info: str | None = Field(default=None, max_length=255)


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(min_length=16, max_length=512)


class LogoutRequest(BaseModel):
    refresh_token: str | None = Field(default=None, min_length=16, max_length=512)
    revoke_all_sessions: bool = False


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=16, max_length=512)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_password_strength(cls, value: str) -> str:
        if not any(ch.isalpha() for ch in value) or not any(ch.isdigit() for ch in value):
            raise ValueError("Password must include at least one letter and one digit.")
        return value


class SwitchRoleRequest(BaseModel):
    role: RoleCode


class UserSummary(BaseModel):
    id: uuid.UUID
    email: EmailStr
    phone: str
    full_name: str
    roles: list[RoleCode]
    active_role: RoleCode
    is_active: bool
    is_verified: bool
    role_verification_status: str | None = None
    last_login_at: datetime | None = None


class AuthTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserSummary


class MessageResponse(BaseModel):
    message: str
    dev_reset_token: str | None = None


class AuditLogOut(BaseModel):
    id: uuid.UUID
    actor_user_id: uuid.UUID | None
    actor_role: str | None
    actor_name: str | None = None
    actor_email: str | None = None
    summary: str | None = None
    action: str
    resource_type: str
    resource_id: str | None
    before_state: dict | None
    after_state: dict | None
    ip_address: str | None
    request_id: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class PharmacistProfileUpsert(BaseModel):
    registration_number: str = Field(min_length=3, max_length=80)
    licensing_authority: str = Field(min_length=2, max_length=120)
    qualification: str | None = Field(default=None, max_length=120)


class PharmacistProfileOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    registration_number: str
    licensing_authority: str
    qualification: str | None
    is_authorized_reviewer: bool
    verified_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
