"""Partner pharmacy and admin partner management routes."""

import uuid

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import CurrentPrincipal, RoleCode, require_roles
from app.core.storage import PrivateFileStorage
from app.modules.inventory.schemas import InventoryMovementOut
from app.modules.medicines.schemas import MedicineCreate, MedicineOut
from app.modules.medicines.service import MedicineService
from app.modules.partners.models import PartnerPharmacy
from app.modules.partners.schemas import (
    PartnerDashboardOut,
    PartnerInventoryCreate,
    PartnerInventoryItemOut,
    PartnerInventoryUpdate,
    PartnerOperatingStatusUpdate,
    PartnerPharmacyOut,
    PartnerVerificationAction,
)
from app.modules.partners.service import PartnerService

router = APIRouter(tags=["partners"])


@router.get("/partner/profile", response_model=PartnerPharmacyOut)
async def get_partner_profile(
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.PARTNER_PHARMACY)),
    db: AsyncSession = Depends(get_db),
) -> PartnerPharmacyOut:
    partner = await PartnerService(db).get_partner_for_user(principal.user_id)
    return PartnerPharmacyOut.model_validate(partner)


@router.get("/partner/dashboard", response_model=PartnerDashboardOut)
async def get_partner_dashboard(
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.PARTNER_PHARMACY)),
    db: AsyncSession = Depends(get_db),
) -> PartnerDashboardOut:
    return await PartnerService(db).get_dashboard(principal)


@router.patch("/partner/operating-status", response_model=PartnerPharmacyOut)
async def update_partner_operating_status(
    payload: PartnerOperatingStatusUpdate,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.PARTNER_PHARMACY)),
    db: AsyncSession = Depends(get_db),
) -> PartnerPharmacyOut:
    return await PartnerService(db).update_operating_status(principal, payload)


@router.get("/partner/inventory", response_model=list[PartnerInventoryItemOut])
async def list_partner_inventory(
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.PARTNER_PHARMACY)),
    db: AsyncSession = Depends(get_db),
) -> list[PartnerInventoryItemOut]:
    return await PartnerService(db).list_inventory(principal)


@router.post(
    "/partner/inventory",
    response_model=PartnerInventoryItemOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_partner_inventory(
    payload: PartnerInventoryCreate,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.PARTNER_PHARMACY)),
    db: AsyncSession = Depends(get_db),
) -> PartnerInventoryItemOut:
    return await PartnerService(db).upsert_inventory(principal, payload)


@router.patch("/partner/inventory/{pinv_id}", response_model=PartnerInventoryItemOut)
async def update_partner_inventory(
    pinv_id: uuid.UUID,
    payload: PartnerInventoryUpdate,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.PARTNER_PHARMACY)),
    db: AsyncSession = Depends(get_db),
) -> PartnerInventoryItemOut:
    return await PartnerService(db).update_inventory_item(principal, pinv_id, payload)


@router.post(
    "/partner/medicines/upload-image",
    status_code=status.HTTP_201_CREATED,
)
async def upload_partner_medicine_image(
    file: UploadFile = File(...),
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.PARTNER_PHARMACY)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    await PartnerService(db).get_partner_for_user(
        principal.user_id, require_approved=True
    )
    data = await file.read()
    filename = PrivateFileStorage().save_medicine_image_bytes(data=data)
    return {"image_url": f"/api/v1/medicines/images/{filename}", "filename": filename}


@router.post(
    "/partner/medicines",
    response_model=MedicineOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_partner_medicine(
    payload: MedicineCreate,
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.PARTNER_PHARMACY)),
    db: AsyncSession = Depends(get_db),
) -> MedicineOut:
    await PartnerService(db).get_partner_for_user(
        principal.user_id, require_approved=True
    )
    return await MedicineService(db).create_medicine(principal, payload)


@router.get("/partner/movements", response_model=list[InventoryMovementOut])
async def list_partner_movements(
    limit: int = Query(default=100, ge=1, le=500),
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.PARTNER_PHARMACY)),
    db: AsyncSession = Depends(get_db),
) -> list[InventoryMovementOut]:
    return await PartnerService(db).list_movements(principal, limit=limit)


@router.get("/admin/partners", response_model=list[PartnerPharmacyOut])
async def list_partners_for_admin(
    verification_status: str | None = Query(default=None),
    _admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> list[PartnerPharmacyOut]:
    stmt = select(PartnerPharmacy).order_by(PartnerPharmacy.created_at.desc())
    if verification_status:
        stmt = stmt.where(
            PartnerPharmacy.verification_status == verification_status.upper()
        )
    rows = (await db.execute(stmt)).scalars().all()
    return [PartnerPharmacyOut.model_validate(row) for row in rows]


@router.post("/admin/partners/{partner_id}/verify", response_model=PartnerPharmacyOut)
async def verify_partner_pharmacy(
    partner_id: uuid.UUID,
    payload: PartnerVerificationAction,
    admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> PartnerPharmacyOut:
    return await PartnerService(db).verify_partner(admin, partner_id, payload)
