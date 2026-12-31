"""FastAPI routes for Hub inventory, batches, movements, and alerts."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import CurrentPrincipal, RoleCode, require_roles
from app.modules.inventory.schemas import (
    BatchRecallRequest,
    HubAdjustRequest,
    HubInventoryItemOut,
    HubStockInRequest,
    InventoryAlertsResponse,
    InventoryMovementOut,
)
from app.modules.inventory.service import InventoryService

router = APIRouter(prefix="/admin/inventory", tags=["inventory"])


@router.get("/hub", response_model=list[HubInventoryItemOut])
async def list_hub_inventory(
    medicine_id: uuid.UUID | None = Query(default=None),
    _admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> list[HubInventoryItemOut]:
    return await InventoryService(db).list_hub_inventory(medicine_id=medicine_id)


@router.post(
    "/hub/stock-in",
    response_model=HubInventoryItemOut,
    status_code=status.HTTP_201_CREATED,
)
async def hub_stock_in(
    payload: HubStockInRequest,
    admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> HubInventoryItemOut:
    return await InventoryService(db).stock_in(admin, payload)


@router.post("/hub/adjust", response_model=HubInventoryItemOut)
async def hub_adjust_stock(
    payload: HubAdjustRequest,
    admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> HubInventoryItemOut:
    return await InventoryService(db).adjust_stock(admin, payload)


@router.post("/batches/{batch_id}/recall")
async def update_batch_recall(
    batch_id: uuid.UUID,
    payload: BatchRecallRequest,
    admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    return await InventoryService(db).set_batch_recall(admin, batch_id, payload)


@router.get("/movements", response_model=list[InventoryMovementOut])
async def list_inventory_movements(
    medicine_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> list[InventoryMovementOut]:
    return await InventoryService(db).list_movements(
        medicine_id=medicine_id, limit=limit
    )


@router.get("/alerts", response_model=InventoryAlertsResponse)
async def get_inventory_alerts(
    expiring_days: int = Query(default=30, ge=1, le=365),
    _admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> InventoryAlertsResponse:
    return await InventoryService(db).get_alerts(expiring_days=expiring_days)
