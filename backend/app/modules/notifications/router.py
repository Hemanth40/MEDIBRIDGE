"""FastAPI routes for in-app notifications."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import CurrentPrincipal, get_current_principal
from app.modules.notifications.schemas import NotificationFeedOut, NotificationOut
from app.modules.notifications.service import NotificationService

router = APIRouter(tags=["notifications"])


@router.get("/notifications", response_model=NotificationFeedOut)
async def list_notifications(
    limit: int = Query(default=50, ge=1, le=100),
    principal: CurrentPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> NotificationFeedOut:
    return await NotificationService(db).list_my_notifications(principal, limit=limit)


@router.post("/notifications/{notification_id}/read", response_model=NotificationOut)
async def mark_notification_read(
    notification_id: uuid.UUID,
    principal: CurrentPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> NotificationOut:
    return await NotificationService(db).mark_read(principal, notification_id)


@router.post("/notifications/read-all")
async def mark_all_notifications_read(
    principal: CurrentPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    return await NotificationService(db).mark_all_read(principal)
