from sqlalchemy import ColumnElement, exists, func, or_, select, update
from sqlalchemy.orm import Session

from ..models import Notification, NotificationKind, Ticket, User, UserRole
from ..schemas.notification import NotificationItem
from .tickets import visible_tickets

_SLA_KINDS = (
    NotificationKind.RESPONSE_AT_RISK, NotificationKind.RESPONSE_BREACHED,
    NotificationKind.RESOLUTION_AT_RISK, NotificationKind.RESOLUTION_BREACHED,
)


def _inbox(user: User) -> ColumnElement[bool]:
    recipient = Notification.recipient_id == user.id
    if user.role == UserRole.ADMIN:
        return recipient
    # Staff privileges and assignments can change while an alert is unread.
    allowed = Notification.kind.not_in(_SLA_KINDS)
    if user.role == UserRole.TECHNICIAN:
        allowed = or_(allowed, exists().where(
            Ticket.id == Notification.ticket_id, Ticket.assignee_id == user.id,
        ))
    return recipient & allowed


def list_notifications(session: Session, user: User) -> list[NotificationItem]:
    # A reassignment can revoke access after delivery. Never snapshot the title.
    tickets = visible_tickets(user).with_only_columns(
        Ticket.id, Ticket.public_id, Ticket.title
    ).subquery()
    query = (
        select(
            Notification.id, Notification.kind, Notification.created_at, Notification.read_at,
            tickets.c.public_id, tickets.c.title,
        )
        .outerjoin(tickets, tickets.c.id == Notification.ticket_id)
        .where(_inbox(user))
        .order_by(Notification.created_at.desc(), Notification.id.desc())
    )
    return [NotificationItem.model_validate(row) for row in session.execute(query).mappings()]


def count_unread(session: Session, user: User) -> int:
    return session.scalar(
        select(func.count()).select_from(Notification).where(
            _inbox(user), Notification.read_at.is_(None),
        )
    ) or 0


def mark_read(session: Session, user: User, notification_id: int | None = None) -> bool:
    statement = update(Notification).where(_inbox(user))
    if notification_id is None:
        statement = statement.where(Notification.read_at.is_(None))
    else:
        statement = statement.where(Notification.id == notification_id)
    result = session.execute(
        statement.values(read_at=func.coalesce(Notification.read_at, func.statement_timestamp()))
    )
    session.commit()
    return result.rowcount > 0
