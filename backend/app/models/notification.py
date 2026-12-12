from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, ForeignKey, Index, UniqueConstraint, func
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.orm import Mapped, mapped_column

from ..database.base import Base


class NotificationKind(StrEnum):
    CREATED = "CREATED"
    ASSIGNED = "ASSIGNED"
    REASSIGNED = "REASSIGNED"
    STATUS_CHANGED = "STATUS_CHANGED"
    RESOLVED = "RESOLVED"
    REOPENED = "REOPENED"
    COMMENT = "COMMENT"
    RESPONSE_AT_RISK = "RESPONSE_AT_RISK"
    RESPONSE_BREACHED = "RESPONSE_BREACHED"
    RESOLUTION_AT_RISK = "RESOLUTION_AT_RISK"
    RESOLUTION_BREACHED = "RESOLUTION_BREACHED"


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    recipient_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"))
    kind: Mapped[NotificationKind] = mapped_column(
        SQLEnum(
            NotificationKind, native_enum=False, create_constraint=True,
            name="ck_notifications_kind",
        )
    )
    # Event or comment ID. For SLA the ticket and kind alone identify the alert.
    source_id: Mapped[int] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint(
            "recipient_id", "ticket_id", "kind", "source_id", name="uq_notifications_source"
        ),
        Index("ix_notifications_recipient_created", "recipient_id", "created_at", "id"),
    )
