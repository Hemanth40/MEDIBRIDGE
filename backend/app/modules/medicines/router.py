"""FastAPI endpoints for medicine discovery and admin catalogue management."""

import uuid

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import CurrentPrincipal, RoleCode, require_roles
from app.core.storage import PrivateFileStorage
from app.modules.medicines.schemas import (
    CategoryCreate,
    CategoryOut,
    CategoryUpdate,
    MedicineCreate,
    MedicineListResponse,
    MedicineOut,
    MedicineSuggestionOut,
    MedicineUpdate,
)
from app.modules.medicines.service import MedicineService

router = APIRouter(tags=["medicines"])


@router.get("/categories", response_model=list[CategoryOut])
async def list_categories(
    include_inactive: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
) -> list[CategoryOut]:
    return await MedicineService(db).list_categories(active_only=not include_inactive)


@router.post(
    "/admin/categories",
    response_model=CategoryOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_category(
    payload: CategoryCreate,
    admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> CategoryOut:
    return await MedicineService(db).create_category(admin, payload)


@router.patch("/admin/categories/{category_id}", response_model=CategoryOut)
async def update_category(
    category_id: uuid.UUID,
    payload: CategoryUpdate,
    admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> CategoryOut:
    return await MedicineService(db).update_category(admin, category_id, payload)


@router.get("/medicines", response_model=MedicineListResponse)
async def list_medicines(
    q: str | None = Query(default=None),
    category_id: uuid.UUID | None = Query(default=None),
    dosage_form: str | None = Query(default=None),
    strength: str | None = Query(default=None),
    rx_required: bool | None = Query(default=None),
    include_inactive: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> MedicineListResponse:
    return await MedicineService(db).search_medicines(
        q=q,
        category_id=category_id,
        dosage_form=dosage_form,
        strength=strength,
        rx_required=rx_required,
        active_only=not include_inactive,
        page=page,
        limit=limit,
    )


@router.get("/medicines/suggestions", response_model=list[MedicineSuggestionOut])
async def suggest_medicines(
    q: str = Query(min_length=1, max_length=100),
    db: AsyncSession = Depends(get_db),
) -> list[MedicineSuggestionOut]:
    return await MedicineService(db).suggest_medicines(q)


@router.post(
    "/admin/medicines/upload-image",
    status_code=status.HTTP_201_CREATED,
)
async def upload_medicine_image(
    file: UploadFile = File(...),
    _admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
) -> dict[str, str]:
    data = await file.read()
    filename = PrivateFileStorage().save_medicine_image_bytes(data=data)
    return {"image_url": f"/api/v1/medicines/images/{filename}", "filename": filename}


@router.get("/medicines/images/{filename}")
async def get_medicine_image(filename: str) -> Response:
    data, mime = PrivateFileStorage().read_medicine_image(filename)
    return Response(
        content=data,
        media_type=mime,
        headers={"Cache-Control": "public, max-age=86400"},
    )


@router.get("/medicines/{medicine_id}", response_model=MedicineOut)
async def get_medicine(
    medicine_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> MedicineOut:
    return await MedicineService(db).get_medicine(medicine_id)


@router.post(
    "/admin/medicines",
    response_model=MedicineOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_medicine(
    payload: MedicineCreate,
    admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> MedicineOut:
    return await MedicineService(db).create_medicine(admin, payload)


@router.patch("/admin/medicines/{medicine_id}", response_model=MedicineOut)
async def update_medicine(
    medicine_id: uuid.UUID,
    payload: MedicineUpdate,
    admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> MedicineOut:
    return await MedicineService(db).update_medicine(admin, medicine_id, payload)
