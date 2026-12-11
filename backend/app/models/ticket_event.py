from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime
from sqlalchemy import Enum as SQLEnum
from sqlalchemy import ForeignKey, Index, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ..database.base import Base

type TicketEventValues = dict[str, str | int | None]


class TicketEventType(StrEnum):
    CREATED = "CREATED"
    ASSIGNED = "ASSIGNED"
    REASSIGNED = "REASSIGNED"
    PRIORITY_CHANGED = "PRIORITY_CHANGED"
    DIAGNOSIS_CHANGED = "DIAGNOSIS_CHANGED"
    STATUS_CHANGED = "STATUS_CHANGED"
    RESOLVED = "RESOLVED"
    REOPENED = "REOPENED"


class TicketEventVisibility(StrEnum):
    PUBLIC = "PUBLIC"
    INTERNAL = "INTERNAL"


class TicketEvent(Base):
    __tablename__ = "ticket_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"))
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    event_type: Mapped[TicketEventType] = mapped_column(
        SQLEnum(
            TicketEventType,
            native_enum=False,
            create_constraint=True,
            name="ck_ticket_events_type",
        )
    )
    visibility: Mapped[TicketEventVisibility] = mapped_column(
        SQLEnum(
            TicketEventVisibility,
            native_enum=False,
            create_constraint=True,
            name="ck_ticket_events_visibility",
        )
    )
    previous_values: Mapped[TicketEventValues | None] = mapped_column(JSONB(none_as_null=True))
    new_values: Mapped[TicketEventValues] = mapped_column(JSONB(none_as_null=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )

    __table_args__ = (
        Index("ix_ticket_events_ticket_created", "ticket_id", "created_at", "id"),
    )
