from datetime import datetime

from sqlalchemy import and_, case, exists, inspect, literal, or_, select, union_all
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..models import (
    Notification,
    NotificationKind,
    Ticket,
    TicketComment,
    TicketCommentVisibility,
    TicketEvent,
    TicketEventType,
    TicketStatus,
    User,
    UserRole,
)
from ..schemas.ticket import SlaState
from .sla import ticket_sla_states

_EVENT_KINDS = {
    TicketEventType.CREATED: NotificationKind.CREATED,
    TicketEventType.ASSIGNED: NotificationKind.ASSIGNED,
    TicketEventType.REASSIGNED: NotificationKind.REASSIGNED,
    TicketEventType.STATUS_CHANGED: NotificationKind.STATUS_CHANGED,
    TicketEventType.RESOLVED: NotificationKind.RESOLVED,
    TicketEventType.REOPENED: NotificationKind.REOPENED,
}


def record_and_notify(
    session: Session, ticket: Ticket, activity: TicketEvent | TicketComment,
) -> None:
    """Persist a new activity and its notifications in the caller's transaction."""
    # A stored activity already went through delivery, even if nobody qualified.
    # Recomputing its audience after a reassignment would notify the wrong users.
    if inspect(activity).has_identity:
        return
    session.add(activity)
    session.flush()

    if isinstance(activity, TicketComment):
        if activity.visibility != TicketCommentVisibility.PUBLIC:
            return
        kind = NotificationKind.COMMENT
    else:
        kind = _EVENT_KINDS.get(activity.event_type)
        if kind is None:
            return

    if kind == NotificationKind.CREATED:
        recipients = User.role.in_([UserRole.ADMIN, UserRole.TECHNICIAN])
    else:
        recipients = or_(
            User.role == UserRole.ADMIN,
            and_(User.role == UserRole.EMPLOYEE, User.id == ticket.requester_id),
            and_(User.role == UserRole.TECHNICIAN, User.id == ticket.assignee_id),
        )
    rows = select(
        User.id, literal(ticket.id), literal(kind.value), literal(activity.id),
        literal(activity.created_at),
    ).where(recipients, User.id != activity.author_id)
    session.execute(
        insert(Notification)
        .from_select(["recipient_id", "ticket_id", "kind", "source_id", "created_at"], rows)
        .on_conflict_do_nothing(constraint="uq_notifications_source")
    )


def notify_pending_sla(session: Session, at: datetime | None = None) -> None:
    response, resolution = ticket_sla_states(at)
    active = Ticket.status.not_in([TicketStatus.RESOLVED, TicketStatus.CLOSED])
    # Evaluate both deadlines against the same database clock.
    alerts = union_all(
        select(
            Ticket.id, Ticket.assignee_id,
            case(
                (response == SlaState.AT_RISK, NotificationKind.RESPONSE_AT_RISK.value),
                else_=NotificationKind.RESPONSE_BREACHED.value,
            ).label("kind"),
        ).where(active, Ticket.first_response_at.is_(None), response != SlaState.ON_TIME),
        select(
            Ticket.id, Ticket.assignee_id,
            case(
                (resolution == SlaState.AT_RISK, NotificationKind.RESOLUTION_AT_RISK.value),
                else_=NotificationKind.RESOLUTION_BREACHED.value,
            ),
        ).where(active, Ticket.resolved_at.is_(None), resolution != SlaState.ON_TIME),
    ).subquery()

    # Skip previously delivered alerts before consuming sequence values on each poll.
    delivered = exists().where(
        Notification.recipient_id == User.id,
        Notification.ticket_id == alerts.c.id,
        Notification.kind == alerts.c.kind,
    )
    rows = (
        select(User.id, alerts.c.id, alerts.c.kind, alerts.c.id)
        .select_from(alerts)
        .join(User, or_(
            User.role == UserRole.ADMIN,
            and_(User.role == UserRole.TECHNICIAN, User.id == alerts.c.assignee_id),
        ))
        .where(~delivered)
    )
    session.execute(
        insert(Notification)
        .from_select(["recipient_id", "ticket_id", "kind", "source_id"], rows)
        .on_conflict_do_nothing(constraint="uq_notifications_source")
    )
