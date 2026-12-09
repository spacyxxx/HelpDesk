from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, Computed, DateTime
from sqlalchemy import Enum as SQLEnum
from sqlalchemy import ForeignKey, Index, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from ..database.base import Base


class TicketPriority(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class TicketStatus(StrEnum):
    OPEN = "OPEN"
    IN_PROGRESS = "IN_PROGRESS"
    WAITING_USER = "WAITING_USER"
    WAITING_THIRD_PARTY = "WAITING_THIRD_PARTY"
    RESOLVED = "RESOLVED"
    CLOSED = "CLOSED"


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))

    __table_args__ = (
        Index("uq_categories_name_lower", func.lower(name), unique=True),
    )


class Ticket(Base):
    __tablename__ = "tickets"

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[str] = mapped_column(
        String(20),
        Computed(
            "'HD-' || lpad(id::text, greatest(6, length(id::text)), '0')",
            persisted=True,
        ),
        unique=True,
    )
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"), index=True)
    requester_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    priority: Mapped[TicketPriority] = mapped_column(
        SQLEnum(
            TicketPriority, native_enum=False, create_constraint=True,
            name="ck_tickets_priority",
        )
    )
    status: Mapped[TicketStatus] = mapped_column(
        SQLEnum(
            TicketStatus, native_enum=False, create_constraint=True,
            name="ck_tickets_status",
        ),
        server_default=TicketStatus.OPEN.value,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.clock_timestamp()
    )
    first_response_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    diagnosis: Mapped[str | None] = mapped_column(Text)
    solution: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint(
            "status NOT IN ('RESOLVED', 'CLOSED') OR "
            "(resolved_at IS NOT NULL AND solution IS NOT NULL AND solution ~ '[^[:space:]]')",
            name="ck_tickets_resolution",
        ),
    )
