"""Pydantic schemas for in-app notifications."""

from datetime import datetime
import uuid

from pydantic import BaseModel


class NotificationOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    title: str
    body: str
    category: str
    reference_type: str | None
    reference_id: uuid.UUID | None
    is_read: bool
    read_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class NotificationFeedOut(BaseModel):
    unread_count: int
    items: list[NotificationOut]
