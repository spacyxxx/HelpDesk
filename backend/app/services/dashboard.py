from datetime import date, datetime, timedelta

from sqlalchemy import ColumnElement, Date, DateTime, Select, and_, cast, func, literal, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.selectable import ScalarSelect

from ..models import Category, Ticket, TicketPriority, TicketStatus, User, UserRole
from ..schemas.dashboard import (
    DailyCount, DashboardOverview, OverviewMetrics, ReportFilters, ReportMetrics,
)
from .tickets import (
    TicketActionError, TicketErrorReason, list_recent_ticket_activity,
    list_recent_tickets, visible_tickets,
)

DASHBOARD_TIMEZONE = "America/Sao_Paulo"


def _local_today(today: date | None) -> ColumnElement[date]:
    if today is not None:
        return literal(today, Date())
    return cast(func.timezone(DASHBOARD_TIMEZONE, func.statement_timestamp()), Date)


def _local_midnight(day: ColumnElement[date]) -> ColumnElement[datetime]:
    return func.timezone(DASHBOARD_TIMEZONE, cast(day, DateTime))


def _is_resolved(
    status: ColumnElement[TicketStatus], resolved_at: ColumnElement[datetime | None],
) -> ColumnElement[bool]:
    return and_(status.in_((TicketStatus.RESOLVED, TicketStatus.CLOSED)), resolved_at.is_not(None))


def _series(rows: Select) -> ScalarSelect:
    grouped = rows.subquery()
    return select(
        func.coalesce(func.json_agg(grouped.table_valued()), func.json_build_array())
    ).scalar_subquery()


def _counts_by(key: ColumnElement) -> Select:
    return select(key, func.count().label("total")).group_by(key).order_by(key)


def get_overview_metrics(
    session: Session, user: User, *, today: date | None = None,
) -> OverviewMetrics:
    visible = visible_tickets(user).with_only_columns(Ticket.status, Ticket.resolved_at).cte()
    day = _local_today(today)
    resolved_today = and_(
        _is_resolved(visible.c.status, visible.c.resolved_at),
        visible.c.resolved_at >= _local_midnight(day),
        visible.c.resolved_at < _local_midnight(day + 1),
    )
    query = select(
        func.count().label("total"),
        func.count().filter(visible.c.status == TicketStatus.OPEN).label("opened"),
        func.count().filter(visible.c.status == TicketStatus.IN_PROGRESS).label("in_progress"),
        func.count().filter(resolved_today).label("resolved_today"),
        _series(_counts_by(visible.c.status)).label("by_status"),
    ).select_from(visible)
    return OverviewMetrics.model_validate(session.execute(query).mappings().one())


def get_dashboard_overview(session: Session, user: User) -> DashboardOverview:
    return DashboardOverview(
        metrics=get_overview_metrics(session, user),
        recent_tickets=list_recent_tickets(session, user),
        recent_activity=list_recent_ticket_activity(session, user),
    )


def get_report_metrics(
    session: Session, user: User, filters: ReportFilters, *, today: date | None = None,
) -> ReportMetrics:
    if user.role != UserRole.ADMIN:
        raise TicketActionError(
            TicketErrorReason.FORBIDDEN, "Relatórios restritos à administração."
        )

    day = _local_today(today)
    days = None if filters.period == "all" else int(filters.period)
    tickets = select(
        Ticket.status, Ticket.category_id, Ticket.priority, Ticket.assignee_id,
        Ticket.created_at, Ticket.resolved_at,
    )
    if days is not None:
        tickets = tickets.where(
            Ticket.created_at >= _local_midnight(day - (days - 1)),
            Ticket.created_at < _local_midnight(day + 1),
        )
    if filters.category_id is not None:
        tickets = tickets.where(Ticket.category_id == filters.category_id)
    if filters.priority is not None:
        tickets = tickets.where(Ticket.priority == filters.priority)
    if filters.technician == "none":
        tickets = tickets.where(Ticket.assignee_id.is_(None))
    elif filters.technician is not None:
        tickets = tickets.where(Ticket.assignee_id == filters.technician)

    # A single statement gives the cards and every series the same PostgreSQL snapshot.
    filtered = tickets.cte("filtered_tickets")
    resolved = _is_resolved(filtered.c.status, filtered.c.resolved_at)
    elapsed_hours = func.extract("epoch", filtered.c.resolved_at - filtered.c.created_at) / 3600
    created_day = cast(func.timezone(DASHBOARD_TIMEZONE, filtered.c.created_at), Date).label("day")
    by_category = (
        select(filtered.c.category_id, Category.name, func.count().label("total"))
        .select_from(filtered)
        .join(Category, Category.id == filtered.c.category_id)
        .group_by(filtered.c.category_id, Category.name)
        .order_by(filtered.c.category_id)
    )
    by_technician = (
        select(
            filtered.c.assignee_id.label("technician_id"),
            func.coalesce(User.name, "Sem responsável").label("name"),
            func.count().label("total"),
        )
        .select_from(filtered)
        .outerjoin(User, User.id == filtered.c.assignee_id)
        .group_by(filtered.c.assignee_id, User.name)
        .order_by(filtered.c.assignee_id.nulls_first())
    )
    query = select(
        day.label("report_day"),
        func.count().label("total"),
        func.count().filter(filtered.c.status == TicketStatus.OPEN).label("opened"),
        func.count().filter(filtered.c.status == TicketStatus.IN_PROGRESS).label("in_progress"),
        func.count().filter(resolved).label("resolved"),
        func.count().filter(filtered.c.priority == TicketPriority.CRITICAL).label("critical"),
        func.avg(elapsed_hours).filter(resolved).label("mean_resolution_hours"),
        _series(_counts_by(filtered.c.status)).label("by_status"),
        _series(by_category).label("by_category"),
        _series(_counts_by(filtered.c.priority)).label("by_priority"),
        _series(by_technician).label("by_technician"),
        _series(_counts_by(created_day)).label("by_day"),
    ).select_from(filtered)
    row = session.execute(query).mappings().one()
    report = ReportMetrics.model_validate(row)
    if days is not None and report.by_day:
        counts = {item.day: item.total for item in report.by_day}
        first_day = row["report_day"] - timedelta(days=days - 1)
        report.by_day = [
            DailyCount(day=current_day, total=counts.get(current_day, 0))
            for current_day in (first_day + timedelta(days=offset) for offset in range(days))
        ]
    return report
