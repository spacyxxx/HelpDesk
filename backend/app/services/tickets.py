from datetime import UTC, datetime
from enum import Enum, auto

from sqlalchemy import (
    ColumnElement, Select, String, and_, case, cast, false, null, or_, select, true,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, load_only
from sqlalchemy.sql.selectable import CTE, Subquery

from ..models import (
    Ticket,
    TicketComment,
    TicketCommentVisibility,
    TicketEvent,
    TicketEventType,
    TicketEventVisibility,
    TicketPriority,
    TicketStatus,
    User,
    UserRole,
)
from ..models.ticket_event import TicketEventValues
from ..schemas.ticket import (
    RecentTicket,
    RecentTicketActivity,
    StaffTicketDetail,
    TicketCommentCreate,
    TicketCommentResponse,
    TicketCreate,
    TicketCreated,
    TicketDetail,
    TicketFilters,
    TicketHistoryEntry,
    TicketStatusChange,
)
from .categories import CategoryNotFound
from .notification_delivery import notify_activity
from .sla import ticket_sla, ticket_sla_states

_TRANSITIONS = {
    TicketStatus.OPEN: {TicketStatus.IN_PROGRESS},
    TicketStatus.IN_PROGRESS: {
        TicketStatus.WAITING_USER, TicketStatus.WAITING_THIRD_PARTY, TicketStatus.RESOLVED,
    },
    TicketStatus.WAITING_USER: {TicketStatus.IN_PROGRESS},
    TicketStatus.WAITING_THIRD_PARTY: {TicketStatus.IN_PROGRESS},
    TicketStatus.RESOLVED: {TicketStatus.CLOSED, TicketStatus.IN_PROGRESS},
    TicketStatus.CLOSED: set(),
}

_INTERNAL_EVENT_TYPES = {
    TicketEventType.ASSIGNED,
    TicketEventType.REASSIGNED,
    TicketEventType.DIAGNOSIS_CHANGED,
}


class TicketErrorReason(Enum):
    NOT_FOUND = auto()
    FORBIDDEN = auto()
    CONFLICT = auto()
    INVALID_TECHNICIAN = auto()


class TicketActionError(Exception):
    def __init__(self, reason: TicketErrorReason, message: str) -> None:
        super().__init__(message)
        self.reason = reason


def create_ticket(session: Session, data: TicketCreate, requester_id: int) -> TicketCreated:
    ticket = Ticket(
        **data.model_dump(),
        requester_id=requester_id,
        priority=TicketPriority.MEDIUM,
    )
    session.add(ticket)
    try:
        session.flush()
        _record_event(
            session,
            ticket,
            requester_id,
            TicketEventType.CREATED,
            previous=None,
            current={
                "category_id": ticket.category_id,
                "priority": ticket.priority.value,
                "status": ticket.status.value,
            },
        )
        result = TicketCreated.model_validate(ticket)
        session.commit()
    except IntegrityError as error:
        session.rollback()
        if error.orig.diag.constraint_name == "tickets_category_id_fkey":
            raise CategoryNotFound("Categoria não encontrada.") from error
        raise
    return result


def _available_tickets() -> ColumnElement[bool]:
    return and_(Ticket.assignee_id.is_(None), Ticket.status == TicketStatus.OPEN)


def visible_tickets(user: User) -> Select[tuple[Ticket]]:
    query = select(Ticket)
    if user.role == UserRole.ADMIN:
        return query
    if user.role == UserRole.TECHNICIAN:
        return query.where(or_(Ticket.assignee_id == user.id, _available_tickets()))
    return query.where(Ticket.requester_id == user.id)


def list_tickets(session: Session, user: User, filters: TicketFilters) -> list[Ticket]:
    query = visible_tickets(user).options(
        load_only(
            Ticket.public_id, Ticket.title, Ticket.category_id, Ticket.priority,
            Ticket.status, Ticket.created_at, Ticket.updated_at,
        )
    )
    for column, value in (
        (Ticket.status, filters.status),
        (Ticket.priority, filters.priority),
        (Ticket.category_id, filters.category_id),
    ):
        if value is not None:
            query = query.where(column == value)
    if filters.queue == "available":
        query = query.where(_available_tickets())
    elif filters.queue == "mine":
        query = query.where(Ticket.assignee_id == user.id)
    if filters.q is not None:
        query = query.where(
            or_(
                Ticket.public_id.icontains(filters.q, autoescape=True),
                Ticket.title.icontains(filters.q, autoescape=True),
            )
        )
    query = query.order_by(Ticket.created_at.desc(), Ticket.id.desc())
    return list(session.scalars(query.offset(filters.offset).limit(filters.limit)))


def get_ticket(
    session: Session, user: User, public_id: str
) -> StaffTicketDetail | TicketDetail | None:
    query = visible_tickets(user).where(Ticket.public_id == public_id)
    if user.role == UserRole.EMPLOYEE:
        ticket = session.scalar(query)
        return TicketDetail.model_validate(ticket) if ticket is not None else None

    row = session.execute(query.add_columns(*ticket_sla_states())).one_or_none()
    if row is None:
        return None
    ticket, response, resolution = row
    schema = StaffTicketDetail if _can_view_internal(ticket, user) else TicketDetail
    detail = schema.model_validate(ticket)
    detail.sla = ticket_sla(ticket, response, resolution)
    return detail


def _can_view_internal(ticket: Ticket, user: User) -> bool:
    return user.role == UserRole.ADMIN or (
        user.role == UserRole.TECHNICIAN and ticket.assignee_id == user.id
    )


def _lock_ticket(session: Session, user: User, public_id: str) -> Ticket:
    ticket = session.scalar(
        visible_tickets(user).where(Ticket.public_id == public_id).with_for_update()
    )
    if ticket is None:
        raise TicketActionError(TicketErrorReason.NOT_FOUND, "Chamado não encontrado.")
    return ticket


def _comment_response(
    comment: TicketComment, author_name: str, author_role: UserRole
) -> TicketCommentResponse:
    return TicketCommentResponse(
        id=comment.id,
        author_id=comment.author_id,
        author_name=author_name,
        author_role=author_role,
        content=comment.content,
        created_at=comment.created_at,
    )


def list_public_comments(
    session: Session, user: User, public_id: str
) -> list[TicketCommentResponse]:
    return _list_comments(session, user, public_id, TicketCommentVisibility.PUBLIC, true())


def _internal_access(user: User) -> ColumnElement[bool]:
    if user.role == UserRole.ADMIN:
        return true()
    if user.role == UserRole.TECHNICIAN:
        return Ticket.assignee_id == user.id
    return false()


def list_internal_notes(
    session: Session, user: User, public_id: str
) -> list[TicketCommentResponse]:
    return _list_comments(
        session, user, public_id, TicketCommentVisibility.INTERNAL, _internal_access(user)
    )


def _list_comments(
    session: Session, user: User, public_id: str, visibility: TicketCommentVisibility,
    allowed: ColumnElement[bool],
) -> list[TicketCommentResponse]:
    # The outer join keeps visible tickets with no matching messages.
    query = (
        visible_tickets(user)
        .with_only_columns(TicketComment, User.name, User.role, allowed.label("allowed"))
        .select_from(Ticket)
        .outerjoin(
            TicketComment,
            and_(
                TicketComment.ticket_id == Ticket.id,
                TicketComment.visibility == visibility,
                allowed,
            ),
        )
        .outerjoin(User, User.id == TicketComment.author_id)
        .where(Ticket.public_id == public_id)
        .order_by(TicketComment.created_at, TicketComment.id)
    )
    rows = session.execute(query).all()
    if not rows:
        raise TicketActionError(TicketErrorReason.NOT_FOUND, "Chamado não encontrado.")
    if not rows[0].allowed:
        raise TicketActionError(TicketErrorReason.FORBIDDEN, "Notas internas restritas.")
    return [
        _comment_response(comment, author_name, author_role)
        for comment, author_name, author_role, _ in rows
        if comment is not None
    ]


def _visible_history(visible: CTE) -> Subquery:
    events = (
        select(
            TicketEvent.id.label("entry_id"),
            TicketEvent.ticket_id,
            cast(TicketEvent.event_type, String).label("event_type"),
            TicketEvent.author_id,
            TicketEvent.created_at,
            (TicketEvent.visibility == TicketEventVisibility.INTERNAL).label("internal"),
            TicketEvent.previous_values,
            TicketEvent.new_values,
            null().label("content"),
        )
        .select_from(visible)
        .join(TicketEvent, TicketEvent.ticket_id == visible.c.id)
        .where(
            or_(visible.c.can_view_internal, TicketEvent.visibility == TicketEventVisibility.PUBLIC)
        )
    )
    is_note = TicketComment.visibility == TicketCommentVisibility.INTERNAL
    messages = (
        select(
            TicketComment.id,
            TicketComment.ticket_id,
            case((is_note, "NOTE"), else_="COMMENT"),
            TicketComment.author_id,
            TicketComment.created_at,
            is_note,
            null(),
            null(),
            TicketComment.content,
        )
        .select_from(visible)
        .join(TicketComment, TicketComment.ticket_id == visible.c.id)
        .where(
            or_(
                visible.c.can_view_internal,
                TicketComment.visibility == TicketCommentVisibility.PUBLIC,
            )
        )
    )
    return events.union_all(messages).subquery()


def _history_order(history: Subquery) -> tuple[ColumnElement, ...]:
    return history.c.created_at.desc(), history.c.entry_id.desc(), history.c.event_type


def list_ticket_history(session: Session, user: User, public_id: str) -> list[TicketHistoryEntry]:
    visible_ticket = (
        visible_tickets(user)
        .with_only_columns(Ticket.id, _internal_access(user).label("can_view_internal"))
        .where(Ticket.public_id == public_id)
        .cte()
    )
    history = _visible_history(visible_ticket)
    # The outer join distinguishes a visible ticket with no entries from a hidden ticket.
    query = (
        select(history, User.name.label("author_name"))
        .select_from(visible_ticket)
        .outerjoin(history, true())
        .outerjoin(User, User.id == history.c.author_id)
        .order_by(*_history_order(history))
    )
    rows = session.execute(query).mappings().all()
    if not rows:
        raise TicketActionError(TicketErrorReason.NOT_FOUND, "Chamado não encontrado.")
    return [TicketHistoryEntry.model_validate(row) for row in rows if row.entry_id is not None]


def list_recent_tickets(session: Session, user: User) -> list[RecentTicket]:
    query = (
        visible_tickets(user)
        .with_only_columns(
            Ticket.public_id, Ticket.title, Ticket.priority, Ticket.status,
            User.name.label("assignee_name"),
        )
        .select_from(Ticket)
        .outerjoin(User, and_(User.id == Ticket.assignee_id, _internal_access(user)))
        .order_by(Ticket.created_at.desc(), Ticket.id.desc())
        .limit(7)
    )
    return [RecentTicket.model_validate(row) for row in session.execute(query).mappings()]


def list_recent_ticket_activity(session: Session, user: User) -> list[RecentTicketActivity]:
    visible = (
        visible_tickets(user)
        .with_only_columns(Ticket.id, _internal_access(user).label("can_view_internal"))
        .cte()
    )
    history = _visible_history(visible)
    # Apply visibility before the limit, then look up titles and authors for those rows only.
    recent = (
        select(
            history.c.entry_id, history.c.ticket_id, history.c.author_id,
            history.c.event_type, history.c.created_at, history.c.internal,
        )
        .order_by(*_history_order(history))
        .limit(16)
        .subquery()
    )
    query = (
        select(
            Ticket.public_id, Ticket.title,
            recent.c.event_type, recent.c.created_at, recent.c.internal,
            User.name.label("author_name"),
        )
        .select_from(recent)
        .join(Ticket, Ticket.id == recent.c.ticket_id)
        .join(User, User.id == recent.c.author_id)
        .order_by(*_history_order(recent))
    )
    return [RecentTicketActivity.model_validate(row) for row in session.execute(query).mappings()]


def create_public_comment(
    session: Session, user: User, public_id: str, data: TicketCommentCreate
) -> TicketCommentResponse:
    return _create_comment(session, user, public_id, data, TicketCommentVisibility.PUBLIC)


def create_internal_note(
    session: Session, user: User, public_id: str, data: TicketCommentCreate
) -> TicketCommentResponse:
    return _create_comment(session, user, public_id, data, TicketCommentVisibility.INTERNAL)


def _create_comment(
    session: Session, user: User, public_id: str, data: TicketCommentCreate,
    visibility: TicketCommentVisibility,
) -> TicketCommentResponse:
    ticket = _lock_ticket(session, user, public_id)
    if visibility == TicketCommentVisibility.INTERNAL and not _can_view_internal(ticket, user):
        raise TicketActionError(TicketErrorReason.FORBIDDEN, "Notas internas restritas.")
    if ticket.status == TicketStatus.CLOSED:
        raise TicketActionError(TicketErrorReason.CONFLICT, "Chamado fechado.")

    comment = TicketComment(
        ticket_id=ticket.id,
        author_id=user.id,
        content=data.content,
        visibility=visibility,
    )
    session.add(comment)
    session.flush()
    notify_activity(session, ticket, comment)
    result = _comment_response(comment, user.name, user.role)
    session.commit()
    return result


def _save_changes(
    session: Session, ticket: Ticket, user: User
) -> StaffTicketDetail | TicketDetail:
    session.flush()
    # Read the generated deadlines and their states after the update, before commit.
    result = get_ticket(session, user, ticket.public_id)
    if result is None:
        raise TicketActionError(TicketErrorReason.NOT_FOUND, "Chamado não encontrado.")
    session.commit()
    return result


def _record_event(
    session: Session,
    ticket: Ticket,
    author_id: int,
    event_type: TicketEventType,
    *,
    previous: TicketEventValues | None,
    current: TicketEventValues,
) -> None:
    if previous is not None:
        current = {field: value for field, value in current.items() if previous[field] != value}
        if not current:
            return
        previous = {field: previous[field] for field in current}

    visibility = (
        TicketEventVisibility.INTERNAL
        if event_type in _INTERNAL_EVENT_TYPES
        else TicketEventVisibility.PUBLIC
    )
    event = TicketEvent(
        ticket_id=ticket.id,
        author_id=author_id,
        event_type=event_type,
        visibility=visibility,
        previous_values=previous,
        new_values=current,
    )
    session.add(event)
    session.flush()
    notify_activity(session, ticket, event)


def _require_active_ticket(ticket: Ticket) -> None:
    if ticket.status in {TicketStatus.RESOLVED, TicketStatus.CLOSED}:
        raise TicketActionError(
            TicketErrorReason.CONFLICT, "O chamado precisa estar em atendimento ou aberto."
        )


def assign_ticket(
    session: Session, user: User, public_id: str, technician_id: int
) -> StaffTicketDetail | TicketDetail:
    ticket = _lock_ticket(session, user, public_id)
    _require_active_ticket(ticket)
    technician = session.scalar(
        select(User.id)
        .where(User.id == technician_id, User.role == UserRole.TECHNICIAN)
        .with_for_update(read=True)
    )
    if technician is None:
        raise TicketActionError(TicketErrorReason.INVALID_TECHNICIAN, "Técnico inválido.")
    _set_assignee(session, ticket, user.id, technician)
    return _save_changes(session, ticket, user)


def _set_assignee(session: Session, ticket: Ticket, author_id: int, assignee_id: int) -> None:
    previous_assignee_id = ticket.assignee_id
    ticket.assignee_id = assignee_id
    _record_event(
        session,
        ticket,
        author_id,
        TicketEventType.ASSIGNED if previous_assignee_id is None else TicketEventType.REASSIGNED,
        previous={"assignee_id": previous_assignee_id},
        current={"assignee_id": assignee_id},
    )


def claim_ticket(
    session: Session, user: User, public_id: str
) -> StaffTicketDetail | TicketDetail:
    ticket = _lock_ticket(session, user, public_id)
    if ticket.status != TicketStatus.OPEN or ticket.assignee_id is not None:
        raise TicketActionError(TicketErrorReason.CONFLICT, "Chamado indisponível para aceite.")
    _set_assignee(session, ticket, user.id, user.id)
    _transition(session, ticket, user.id, TicketStatus.IN_PROGRESS)
    return _save_changes(session, ticket, user)


def change_priority(
    session: Session, user: User, public_id: str, priority: TicketPriority
) -> StaffTicketDetail | TicketDetail:
    ticket = _lock_ticket(session, user, public_id)
    if ticket.status == TicketStatus.CLOSED:
        raise TicketActionError(TicketErrorReason.CONFLICT, "Chamado fechado.")
    previous_priority = ticket.priority
    ticket.priority = priority
    _record_event(
        session,
        ticket,
        user.id,
        TicketEventType.PRIORITY_CHANGED,
        previous={"priority": previous_priority.value},
        current={"priority": priority.value},
    )
    return _save_changes(session, ticket, user)


def record_diagnosis(
    session: Session, user: User, public_id: str, diagnosis: str
) -> StaffTicketDetail | TicketDetail:
    ticket = _lock_ticket(session, user, public_id)
    _require_responsible_technician(ticket, user)
    _require_active_ticket(ticket)
    previous_diagnosis = ticket.diagnosis
    ticket.diagnosis = diagnosis
    _record_event(
        session,
        ticket,
        user.id,
        TicketEventType.DIAGNOSIS_CHANGED,
        previous={"diagnosis": previous_diagnosis},
        current={"diagnosis": diagnosis},
    )
    return _save_changes(session, ticket, user)


def _require_responsible_technician(ticket: Ticket, user: User) -> None:
    if user.role != UserRole.TECHNICIAN or ticket.assignee_id != user.id:
        raise TicketActionError(
            TicketErrorReason.FORBIDDEN, "Ação reservada ao técnico responsável."
        )


def change_status(
    session: Session, user: User, public_id: str, change: TicketStatusChange
) -> StaffTicketDetail | TicketDetail:
    ticket = _lock_ticket(session, user, public_id)
    target = change.status
    if target == TicketStatus.CLOSED or (
        ticket.status == TicketStatus.RESOLVED and target == TicketStatus.IN_PROGRESS
    ):
        if user.role != UserRole.ADMIN and ticket.requester_id != user.id:
            raise TicketActionError(
                TicketErrorReason.FORBIDDEN, "Ação reservada ao solicitante ou administrador."
            )
    else:
        _require_responsible_technician(ticket, user)

    if target not in _TRANSITIONS[ticket.status]:
        raise TicketActionError(TicketErrorReason.CONFLICT, "Transição de status inválida.")
    _transition(session, ticket, user.id, target, change.solution)
    return _save_changes(session, ticket, user)


def _status_values(ticket: Ticket) -> TicketEventValues:
    return {
        "status": ticket.status.value,
        "first_response_at": (
            ticket.first_response_at.isoformat() if ticket.first_response_at is not None else None
        ),
        "solution": ticket.solution,
        "resolved_at": ticket.resolved_at.isoformat() if ticket.resolved_at is not None else None,
    }


def _transition(
    session: Session,
    ticket: Ticket,
    author_id: int,
    target: TicketStatus,
    solution: str | None = None,
) -> None:
    previous = _status_values(ticket)
    now = datetime.now(UTC)
    event_type = TicketEventType.STATUS_CHANGED
    if ticket.status == TicketStatus.OPEN and ticket.first_response_at is None:
        ticket.first_response_at = now
    if target == TicketStatus.RESOLVED:
        ticket.solution = solution
        ticket.resolved_at = now
        event_type = TicketEventType.RESOLVED
    elif ticket.status == TicketStatus.RESOLVED and target == TicketStatus.IN_PROGRESS:
        ticket.solution = None
        ticket.resolved_at = None
        event_type = TicketEventType.REOPENED
    ticket.status = target
    _record_event(
        session, ticket, author_id, event_type, previous=previous, current=_status_values(ticket)
    )
