from datetime import datetime

from pydantic import BaseModel

from ..models import NotificationKind


class NotificationItem(BaseModel):
    id: int
    kind: NotificationKind
    created_at: datetime
    read_at: datetime | None
    public_id: str | None
    title: str | None


class UnreadCount(BaseModel):
    unread: int
