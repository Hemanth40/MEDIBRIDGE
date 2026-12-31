"""FastAPI route for Admin operational reports."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import CurrentPrincipal, RoleCode, require_roles
from app.modules.reports.schemas import AdminReportsSummaryOut
from app.modules.reports.service import ReportsService

router = APIRouter(tags=["reports"])


@router.get("/admin/reports/summary", response_model=AdminReportsSummaryOut)
async def get_admin_reports_summary(
    _admin: CurrentPrincipal = Depends(require_roles(RoleCode.ADMIN_PHARMACIST)),
    db: AsyncSession = Depends(get_db),
) -> AdminReportsSummaryOut:
    return await ReportsService(db).get_summary()
