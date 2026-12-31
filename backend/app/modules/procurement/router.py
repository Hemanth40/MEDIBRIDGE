"""FastAPI routes for partner sourcing requests and handover lifecycle."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import CurrentPrincipal, RoleCode, require_roles
from app.modules.procurement.schemas import (
    AdminCreateProcurementRequest,
    PartnerAcceptRequest,
    PartnerRejectRequest,
    ProcurementRequestOut,
)
from app.modules.procurement.service import ProcurementService

router = APIRouter(tags=["procurement"])


@router.post(
    "/admin/procurement/requests",
    response_model=ProcurementRequestOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_procurement_request(
    payload: AdminCreateProcurementRequest,
    admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> ProcurementRequestOut:
    return await ProcurementService(db).admin_create_manual_request(admin, payload)


@router.get("/partner/requests", response_model=list[ProcurementRequestOut])
async def list_partner_requests(
    status_filter: str | None = Query(default=None, alias="status"),
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.PARTNER_PHARMACY)),
    db: AsyncSession = Depends(get_db),
) -> list[ProcurementRequestOut]:
    return await ProcurementService(db).list_partner_requests(
        principal, status=status_filter
    )


@router.post(
    "/partner/requests/{request_id}/accept",
    response_model=ProcurementRequestOut,
)
async def accept_partner_request(
    request_id: uuid.UUID,
    payload: PartnerAcceptRequest,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.PARTNER_PHARMACY)),
    db: AsyncSession = Depends(get_db),
) -> ProcurementRequestOut:
    return await ProcurementService(db).accept_request(principal, request_id, payload)


@router.post(
    "/partner/requests/{request_id}/reject",
    response_model=ProcurementRequestOut,
)
async def reject_partner_request(
    request_id: uuid.UUID,
    payload: PartnerRejectRequest,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.PARTNER_PHARMACY)),
    db: AsyncSession = Depends(get_db),
) -> ProcurementRequestOut:
    return await ProcurementService(db).reject_request(principal, request_id, payload)


@router.post(
    "/partner/requests/{request_id}/preparing",
    response_model=ProcurementRequestOut,
)
async def mark_partner_request_preparing(
    request_id: uuid.UUID,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.PARTNER_PHARMACY)),
    db: AsyncSession = Depends(get_db),
) -> ProcurementRequestOut:
    return await ProcurementService(db).mark_preparing(principal, request_id)


@router.post(
    "/partner/requests/{request_id}/ready-for-pickup",
    response_model=ProcurementRequestOut,
)
async def mark_partner_request_ready(
    request_id: uuid.UUID,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.PARTNER_PHARMACY)),
    db: AsyncSession = Depends(get_db),
) -> ProcurementRequestOut:
    return await ProcurementService(db).mark_ready_for_pickup(principal, request_id)


@router.post(
    "/partner/requests/{request_id}/handover",
    response_model=ProcurementRequestOut,
)
async def confirm_partner_handover(
    request_id: uuid.UUID,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.PARTNER_PHARMACY)),
    db: AsyncSession = Depends(get_db),
) -> ProcurementRequestOut:
    return await ProcurementService(db).confirm_handover(principal, request_id)
