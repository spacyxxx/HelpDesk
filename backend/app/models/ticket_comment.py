from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime
from sqlalchemy import Enum as SQLEnum
from sqlalchemy import ForeignKey, Index, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from ..database.base import Base


class TicketCommentVisibility(StrEnum):
    PUBLIC = "PUBLIC"
    INTERNAL = "INTERNAL"


class TicketComment(Base):
    __tablename__ = "ticket_comments"

    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"))
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    content: Mapped[str] = mapped_column(Text)
    visibility: Mapped[TicketCommentVisibility] = mapped_column(
        SQLEnum(
            TicketCommentVisibility,
            native_enum=False,
            create_constraint=True,
            name="ck_ticket_comments_visibility",
        )
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint("content ~ '[^[:space:]]'", name="ck_ticket_comments_content"),
        Index("ix_ticket_comments_ticket_created", "ticket_id", "created_at", "id"),
    )
