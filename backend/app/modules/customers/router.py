"""Customer profile and delivery address routes."""

import uuid

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import CurrentPrincipal, RoleCode, require_roles
from app.modules.customers.schemas import (
    AddressCreate,
    AddressOut,
    AddressUpdate,
    AdminCustomerOut,
    AdminCustomerStatusUpdate,
    CustomerProfileOut,
    CustomerProfileUpdate,
)
from app.modules.customers.service import CustomerService

router = APIRouter(prefix="/customers/me", tags=["customers"])
admin_router = APIRouter(tags=["admin-customers"])


@router.get("/profile", response_model=CustomerProfileOut)
async def get_my_profile(
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.CUSTOMER)),
    db: AsyncSession = Depends(get_db),
) -> CustomerProfileOut:
    return await CustomerService(db).get_profile(principal)


@router.patch("/profile", response_model=CustomerProfileOut)
async def update_my_profile(
    payload: CustomerProfileUpdate,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.CUSTOMER)),
    db: AsyncSession = Depends(get_db),
) -> CustomerProfileOut:
    return await CustomerService(db).update_profile(principal, payload)


@router.get("/addresses", response_model=list[AddressOut])
async def list_my_addresses(
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.CUSTOMER)),
    db: AsyncSession = Depends(get_db),
) -> list[AddressOut]:
    return await CustomerService(db).list_addresses(principal)


@router.post("/addresses", response_model=AddressOut, status_code=status.HTTP_201_CREATED)
async def create_my_address(
    payload: AddressCreate,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.CUSTOMER)),
    db: AsyncSession = Depends(get_db),
) -> AddressOut:
    return await CustomerService(db).create_address(principal, payload)


@router.patch("/addresses/{address_id}", response_model=AddressOut)
async def update_my_address(
    address_id: uuid.UUID,
    payload: AddressUpdate,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.CUSTOMER)),
    db: AsyncSession = Depends(get_db),
) -> AddressOut:
    return await CustomerService(db).update_address(principal, address_id, payload)


@router.post("/addresses/{address_id}/default", response_model=AddressOut)
async def set_my_default_address(
    address_id: uuid.UUID,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.CUSTOMER)),
    db: AsyncSession = Depends(get_db),
) -> AddressOut:
    return await CustomerService(db).set_default_address(principal, address_id)


@router.delete("/addresses/{address_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_my_address(
    address_id: uuid.UUID,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.CUSTOMER)),
    db: AsyncSession = Depends(get_db),
) -> Response:
    await CustomerService(db).delete_address(principal, address_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@admin_router.get("/admin/customers", response_model=list[AdminCustomerOut])
async def list_customers_for_admin(
    _admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> list[AdminCustomerOut]:
    return await CustomerService(db).list_customers_for_admin()


@admin_router.patch(
    "/admin/customers/{user_id}/status", response_model=AdminCustomerOut
)
async def update_customer_status_for_admin(
    user_id: uuid.UUID,
    payload: AdminCustomerStatusUpdate,
    admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> AdminCustomerOut:
    return await CustomerService(db).set_customer_active_status(
        admin,
        user_id,
        is_active=payload.is_active,
        reason=payload.reason,
    )
