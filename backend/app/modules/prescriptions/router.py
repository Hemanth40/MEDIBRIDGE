"""FastAPI endpoints for private prescription upload, AI extraction, and pharmacist review."""

import uuid

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Query,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import CurrentPrincipal, RoleCode, require_roles
from app.core.rate_limit import rate_limit_dependency
from app.modules.prescriptions.schemas import (
    PrescriptionOut,
    PrescriptionReviewRequest,
)
from app.modules.prescriptions.service import PrescriptionService

router = APIRouter(tags=["prescriptions"])


@router.post(
    "/prescriptions/upload",
    response_model=PrescriptionOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[
        Depends(rate_limit_dependency("rx:upload", max_requests=12, window_seconds=60))
    ],
)
async def upload_prescription(
    file: UploadFile = File(...),
    customer_notes: str | None = Form(default=None),
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.CUSTOMER)),
    db: AsyncSession = Depends(get_db),
) -> PrescriptionOut:
    raw_bytes = await file.read()
    return await PrescriptionService(db).upload_prescription(
        principal,
        file_bytes=raw_bytes,
        original_filename=file.filename or "prescription.jpg",
        declared_mime=file.content_type,
        customer_notes=customer_notes,
    )


@router.post(
    "/prescriptions/{prescription_id}/replace",
    response_model=PrescriptionOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[
        Depends(rate_limit_dependency("rx:upload", max_requests=12, window_seconds=60))
    ],
)
async def replace_prescription(
    prescription_id: uuid.UUID,
    file: UploadFile = File(...),
    customer_notes: str | None = Form(default=None),
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.CUSTOMER)),
    db: AsyncSession = Depends(get_db),
) -> PrescriptionOut:
    raw_bytes = await file.read()
    return await PrescriptionService(db).upload_prescription(
        principal,
        file_bytes=raw_bytes,
        original_filename=file.filename or "prescription_replacement.jpg",
        declared_mime=file.content_type,
        customer_notes=customer_notes,
        replaced_from_id=prescription_id,
    )


@router.get("/prescriptions/mine", response_model=list[PrescriptionOut])
async def list_my_prescriptions(
    principal: CurrentPrincipal = Depends(require_roles(RoleCode.CUSTOMER)),
    db: AsyncSession = Depends(get_db),
) -> list[PrescriptionOut]:
    return await PrescriptionService(db).list_mine(principal)


@router.get("/prescriptions/{prescription_id}", response_model=PrescriptionOut)
async def get_prescription(
    prescription_id: uuid.UUID,
    principal: CurrentPrincipal = Depends(
        require_roles(RoleCode.CUSTOMER, RoleCode.ADMIN_PHARMACIST)
    ),
    db: AsyncSession = Depends(get_db),
) -> PrescriptionOut:
    return await PrescriptionService(db).get_detail(principal, prescription_id)


@router.get("/prescriptions/{prescription_id}/file")
async def download_prescription_file(
    prescription_id: uuid.UUID,
    principal: CurrentPrincipal = Depends(
        require_roles(RoleCode.CUSTOMER, RoleCode.ADMIN_PHARMACIST)
    ),
    db: AsyncSession = Depends(get_db),
) -> Response:
    content, mime_type, filename = await PrescriptionService(db).get_private_file(
        principal, prescription_id
    )
    safe_name = filename.replace('"', "")
    return Response(
        content=content,
        media_type=mime_type,
        headers={
            "Content-Disposition": f'inline; filename="{safe_name}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/prescriptions/{prescription_id}/preview")
async def preview_prescription_image(
    prescription_id: uuid.UUID,
    page: int = Query(default=1, ge=1, le=20),
    principal: CurrentPrincipal = Depends(
        require_roles(RoleCode.CUSTOMER, RoleCode.ADMIN_PHARMACIST)
    ),
    db: AsyncSession = Depends(get_db),
) -> Response:
    png_bytes, total_pages = await PrescriptionService(db).get_private_preview(
        principal, prescription_id, page=page
    )
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={
            "Cache-Control": "no-store",
            "X-Total-Pages": str(total_pages),
        },
    )


@router.get("/admin/prescriptions/queue", response_model=list[PrescriptionOut])
async def list_pharmacist_review_queue(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
    _admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> list[PrescriptionOut]:
    return await PrescriptionService(db).list_review_queue(
        status=status_filter, limit=limit
    )


@router.post("/admin/prescriptions/{prescription_id}/review", response_model=PrescriptionOut)
async def review_prescription(
    prescription_id: uuid.UUID,
    payload: PrescriptionReviewRequest,
    admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> PrescriptionOut:
    return await PrescriptionService(db).review_prescription(admin, prescription_id, payload)
