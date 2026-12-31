"""FastAPI endpoints for multi-source fulfilment allocation, packages, and reassignment."""

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import CurrentPrincipal, RoleCode, require_roles
from app.modules.fulfilment.schemas import (
    AllocationPlanOut,
    FulfilmentOut,
    HubAdvanceRequest,
    OrderAllocateRequest,
    OrderAllocationResultOut,
    PartnerCandidateOut,
    ReassignPartnerRequest,
)
from app.modules.fulfilment.service import FulfilmentService

router = APIRouter(tags=["fulfilment"])


@router.get(
    "/admin/orders/{order_id}/allocation-plan",
    response_model=AllocationPlanOut,
)
async def preview_order_allocation_plan(
    order_id: uuid.UUID,
    preferred_partner_id: uuid.UUID | None = None,
    _admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> AllocationPlanOut:
    return await FulfilmentService(db).build_allocation_plan(
        order_id, preferred_partner_id=preferred_partner_id
    )


@router.post(
    "/admin/orders/{order_id}/allocate",
    response_model=OrderAllocationResultOut,
    status_code=status.HTTP_200_OK,
)
async def allocate_order_packages(
    order_id: uuid.UUID,
    payload: OrderAllocateRequest,
    admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> OrderAllocationResultOut:
    return await FulfilmentService(db).allocate_order(admin, order_id, payload)


@router.get(
    "/admin/orders/{order_id}/fulfilments",
    response_model=list[FulfilmentOut],
)
async def list_admin_order_fulfilments(
    order_id: uuid.UUID,
    admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> list[FulfilmentOut]:
    return await FulfilmentService(db).get_order_fulfilments(admin, order_id)


@router.get(
    "/orders/{order_id}/fulfilments",
    response_model=list[FulfilmentOut],
)
async def list_customer_or_admin_order_fulfilments(
    order_id: uuid.UUID,
    principal: CurrentPrincipal = Depends(
        require_roles(RoleCode.CUSTOMER, RoleCode.ADMIN_PHARMACIST)
    ),
    db: AsyncSession = Depends(get_db),
) -> list[FulfilmentOut]:
    return await FulfilmentService(db).get_order_fulfilments(principal, order_id)


@router.get(
    "/admin/fulfilments/{fulfilment_id}/candidates",
    response_model=list[PartnerCandidateOut],
)
async def list_fulfilment_partner_candidates(
    fulfilment_id: uuid.UUID,
    _admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> list[PartnerCandidateOut]:
    return await FulfilmentService(db).list_package_candidates(fulfilment_id)


@router.post(
    "/admin/fulfilments/{fulfilment_id}/reassign-partner",
    response_model=FulfilmentOut,
)
async def reassign_fulfilment_partner(
    fulfilment_id: uuid.UUID,
    payload: ReassignPartnerRequest,
    admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> FulfilmentOut:
    return await FulfilmentService(db).reassign_partner(admin, fulfilment_id, payload)


@router.post(
    "/admin/fulfilments/{fulfilment_id}/hub-advance",
    response_model=FulfilmentOut,
)
async def advance_hub_package_status(
    fulfilment_id: uuid.UUID,
    payload: HubAdvanceRequest,
    admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> FulfilmentOut:
    return await FulfilmentService(db).advance_hub_package(admin, fulfilment_id, payload)
