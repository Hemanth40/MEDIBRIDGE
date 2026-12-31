"""In-app notification persistence and scoped user inbox service."""

import uuid

from sqlalchemy import desc, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import utc_now
from app.core.exceptions import AuthorizationError, NotFoundError
from app.core.permissions import CurrentPrincipal, RoleCode
from app.modules.auth.models import UserRole
from app.modules.notifications.models import Notification
from app.modules.notifications.schemas import NotificationFeedOut, NotificationOut


class NotificationService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create_in_tx(
        self,
        *,
        user_id: uuid.UUID,
        title: str,
        body: str,
        category: str,
        reference_type: str | None = None,
        reference_id: uuid.UUID | None = None,
    ) -> Notification:
        notif = Notification(
            user_id=user_id,
            title=title[:160],
            body=body,
            category=category[:40],
            reference_type=reference_type,
            reference_id=reference_id,
        )
        self.db.add(notif)
        return notif

    async def notify_admins_in_tx(
        self,
        *,
        title: str,
        body: str,
        category: str,
        reference_type: str | None = None,
        reference_id: uuid.UUID | None = None,
    ) -> int:
        from app.modules.auth.models import Role

        admin_user_ids = (
            await self.db.execute(
                select(UserRole.user_id)
                .join(Role, UserRole.role_id == Role.id)
                .where(
                    Role.code == RoleCode.ADMIN_PHARMACIST.value,
                    UserRole.is_active.is_(True),
                )
            )
        ).scalars().all()
        for uid in set(admin_user_ids):
            await self.create_in_tx(
                user_id=uid,
                title=title,
                body=body,
                category=category,
                reference_type=reference_type,
                reference_id=reference_id,
            )
        return len(admin_user_ids)

    async def list_my_notifications(
        self, principal: CurrentPrincipal, *, limit: int = 50
    ) -> NotificationFeedOut:
        unread = await self.db.scalar(
            select(func.count(Notification.id)).where(
                Notification.user_id == principal.user_id,
                Notification.is_read.is_(False),
            )
        )
        rows = list(
            (
                await self.db.execute(
                    select(Notification)
                    .where(Notification.user_id == principal.user_id)
                    .order_by(desc(Notification.created_at))
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return NotificationFeedOut(
            unread_count=int(unread or 0),
            items=[NotificationOut.model_validate(r) for r in rows],
        )

    async def mark_read(
        self, principal: CurrentPrincipal, notification_id: uuid.UUID
    ) -> NotificationOut:
        notif = (
            await self.db.execute(
                select(Notification).where(Notification.id == notification_id)
            )
        ).scalar_one_or_none()
        if notif is None:
            raise NotFoundError("Notification not found.")
        if notif.user_id != principal.user_id:
            raise AuthorizationError("Not authorized to access this notification.")

        if not notif.is_read:
            notif.is_read = True
            notif.read_at = utc_now()
            await self.db.commit()
            await self.db.refresh(notif)
        return NotificationOut.model_validate(notif)

    async def mark_all_read(self, principal: CurrentPrincipal) -> dict[str, int]:
        res = await self.db.execute(
            update(Notification)
            .where(
                Notification.user_id == principal.user_id,
                Notification.is_read.is_(False),
            )
            .values(is_read=True, read_at=utc_now())
        )
        await self.db.commit()
        return {"marked_read": int(res.rowcount or 0)}
