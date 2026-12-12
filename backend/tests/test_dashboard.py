from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import event, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.models import (
    Category,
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
from app.schemas.dashboard import ReportFilters
from app.schemas.user import UserCreate
from app.services.dashboard import get_dashboard_overview, get_overview_metrics, get_report_metrics
from app.services.tickets import TicketActionError, TicketErrorReason
from app.services.users import create_user
from tests.conftest import migrated_test_database

TODAY = date(2026, 12, 11)


@dataclass
class DashboardSample:
    session: Session
    admin: User
    employee: User
    technician: User
    other_technician: User
    category: Category
    resolved_ticket: Ticket


@pytest.fixture(scope="module")
def dashboard_db() -> Iterator[Engine]:
    with migrated_test_database() as engine:
        yield engine


@pytest.fixture
def sample(dashboard_db: Engine, password: str) -> Iterator[DashboardSample]:
    with Session(dashboard_db) as session:
        profiles = [
            ("Administrador", "admin", UserRole.ADMIN),
            ("Solicitante", "employee", UserRole.EMPLOYEE),
            ("Técnico", "technician", UserRole.TECHNICIAN),
            ("Técnico", "other-technician", UserRole.TECHNICIAN),
            ("Outro solicitante", "other-employee", UserRole.EMPLOYEE),
        ]
        admin, employee, technician, other_technician, other_employee = [
            create_user(
                session,
                UserCreate(
                    name=name, email=f"{account}@example.com", role=role, password=password,
                ),
            )
            for name, account, role in profiles
        ]
        network = Category(name="Redes do dashboard")
        software = Category(name="Sistemas do dashboard")
        session.add_all([network, software])
        session.flush()

        rows = [
            (network, employee, None, "OPEN", "CRITICAL", "2026-12-05T03:00:00Z", None),
            (network, employee, technician, "IN_PROGRESS", "HIGH", "2026-12-11T02:59:59Z", None),
            (
                software, other_employee, other_technician, "WAITING_USER", "MEDIUM",
                "2026-12-11T03:00:00Z", None,
            ),
            (
                software, employee, technician, "RESOLVED", "CRITICAL",
                "2026-12-11T10:00:00Z", "2026-12-11T12:00:00Z",
            ),
            (
                software, other_employee, other_technician, "CLOSED", "LOW",
                "2026-12-11T09:00:00Z", "2026-12-11T15:00:00Z",
            ),
            (
                network, employee, technician, "CLOSED", "LOW",
                "2026-12-05T02:59:59Z", "2026-12-11T03:00:00Z",
            ),
            (
                network, other_employee, other_technician, "OPEN", "LOW",
                "2026-12-12T03:00:00Z", None,
            ),
        ]
        tickets = [
            Ticket(
                title=f"Chamado {index} do dashboard",
                description="Registro de teste",
                category_id=category.id,
                requester_id=requester.id,
                assignee_id=assignee.id if assignee else None,
                status=TicketStatus(status),
                priority=TicketPriority(priority),
                created_at=datetime.fromisoformat(created_at),
                resolved_at=datetime.fromisoformat(resolved_at) if resolved_at else None,
                solution="Atendimento concluído" if resolved_at else None,
            )
            for index, (category, requester, assignee, status, priority, created_at, resolved_at)
            in enumerate(rows, start=1)
        ]
        session.add_all(tickets)
        session.flush()
        yield DashboardSample(
            session, admin, employee, technician, other_technician, software, tickets[3],
        )


def test_report_aggregates_one_period_by_local_day(sample: DashboardSample) -> None:
    report = get_report_metrics(
        sample.session, sample.admin, ReportFilters(period="7"), today=TODAY,
    )

    assert (report.total, report.opened, report.in_progress) == (5, 1, 1)
    assert (report.resolved, report.critical) == (2, 2)
    assert report.mean_resolution_hours == 4.0
    assert {row.status: row.total for row in report.by_status} == {
        TicketStatus.OPEN: 1,
        TicketStatus.IN_PROGRESS: 1,
        TicketStatus.WAITING_USER: 1,
        TicketStatus.RESOLVED: 1,
        TicketStatus.CLOSED: 1,
    }
    assert {row.name: row.total for row in report.by_category} == {
        "Redes do dashboard": 2, "Sistemas do dashboard": 3,
    }
    assert {row.priority: row.total for row in report.by_priority} == {
        TicketPriority.CRITICAL: 2, TicketPriority.HIGH: 1, TicketPriority.MEDIUM: 1,
        TicketPriority.LOW: 1,
    }
    assert {row.technician_id: row.total for row in report.by_technician} == {
        None: 1, sample.technician.id: 2, sample.other_technician.id: 2,
    }
    assert [row.name for row in report.by_technician if row.technician_id is not None] == [
        sample.technician.name, sample.technician.name,
    ]
    assert [(row.day.day, row.total) for row in report.by_day] == [
        (5, 1), (6, 0), (7, 0), (8, 0), (9, 0), (10, 1), (11, 3),
    ]


def test_report_combines_filters_and_keeps_unassigned_group(sample: DashboardSample) -> None:
    combined = ReportFilters(
        period="7", category_id=sample.category.id,
        priority=TicketPriority.CRITICAL, technician=sample.technician.id,
    )
    report = get_report_metrics(sample.session, sample.admin, combined, today=TODAY)
    assert report.total == report.resolved == report.critical == 1
    assert report.mean_resolution_hours == 2.0
    assert [row.category_id for row in report.by_category] == [sample.category.id]
    assert [row.technician_id for row in report.by_technician] == [sample.technician.id]
    assert sum(row.total for row in report.by_day) == 1

    unassigned = get_report_metrics(
        sample.session, sample.admin, ReportFilters(period="7", technician="none"), today=TODAY,
    )
    assert unassigned.total == unassigned.opened == 1
    assert unassigned.mean_resolution_hours is None
    assert [row.model_dump() for row in unassigned.by_technician] == [
        {"technician_id": None, "name": "Sem responsável", "total": 1},
    ]


def test_report_presets_and_empty_collections(sample: DashboardSample) -> None:
    default = get_report_metrics(sample.session, sample.admin, ReportFilters(), today=TODAY)
    assert default.total == 6 and len(default.by_day) == 30
    last_quarter = get_report_metrics(
        sample.session, sample.admin, ReportFilters(period="90"), today=TODAY,
    )
    assert last_quarter.total == 6 and len(last_quarter.by_day) == 90

    all_time = get_report_metrics(
        sample.session, sample.admin, ReportFilters(period="all"), today=TODAY,
    )
    assert all_time.total == 7
    assert [(row.day.day, row.total) for row in all_time.by_day] == [
        (4, 1), (5, 1), (10, 1), (11, 3), (12, 1),
    ]

    empty = get_report_metrics(
        sample.session, sample.admin, ReportFilters(category_id=2_147_483_647), today=TODAY,
    )
    assert empty.model_dump() == {
        "total": 0, "opened": 0, "in_progress": 0, "resolved": 0, "critical": 0,
        "mean_resolution_hours": None, "by_status": [], "by_category": [],
        "by_priority": [], "by_technician": [], "by_day": [],
        "sla_policies": [
            {"priority": "LOW", "first_response_minutes": 480, "resolution_minutes": 2880},
            {"priority": "MEDIUM", "first_response_minutes": 240, "resolution_minutes": 1440},
            {"priority": "HIGH", "first_response_minutes": 60, "resolution_minutes": 480},
            {"priority": "CRITICAL", "first_response_minutes": 15, "resolution_minutes": 240},
        ],
    }


def test_report_windows_use_sao_paulo_midnight_across_years(sample: DashboardSample) -> None:
    session = sample.session
    session.execute(text("SET LOCAL TIME ZONE 'Asia/Tokyo'"))
    category = Category(name="Virada do ano")
    session.add(category)
    session.flush()

    # Midnight in São Paulo immediately after the last day of the report.
    today = date(2027, 1, 1)
    end = datetime(2027, 1, 2, 3, tzinfo=UTC)
    for days in (90, 30, 7, 0):
        boundary = end - timedelta(days=days)
        for opened in (boundary - timedelta(microseconds=1), boundary):
            ticket = Ticket(
                title="Aguardando fornecedor", description="Abertura no limite do período",
                requester_id=sample.employee.id, assignee_id=sample.technician.id,
                category_id=category.id, priority=TicketPriority.HIGH,
                status=TicketStatus.WAITING_THIRD_PARTY, created_at=opened,
            )
            session.add(ticket)
    session.flush()

    for period, expected in (("7", 2), ("30", 4), ("90", 6), ("all", 8)):
        filters = ReportFilters(period=period, category_id=category.id)
        report = get_report_metrics(session, sample.admin, filters, today=today)
        assert report.total == expected
        assert report.opened == report.in_progress == report.resolved == report.critical == 0
        assert report.mean_resolution_hours is None
        assert [item.status for item in report.by_status] == [TicketStatus.WAITING_THIRD_PARTY]
        for series in (
            report.by_status, report.by_category, report.by_priority,
            report.by_technician, report.by_day,
        ):
            assert sum(item.total for item in series) == expected
        if period == "all":
            assert [item.day for item in report.by_day] == [
                today - timedelta(days=offset) for offset in (90, 89, 30, 29, 7, 6, 0, -1)
            ]
        else:
            assert [item.day for item in report.by_day] == [
                today - timedelta(days=offset) for offset in reversed(range(int(period)))
            ]
            assert report.by_day[0].total == report.by_day[-1].total == 1


def test_report_recomputes_groups_after_a_reopen(sample: DashboardSample) -> None:
    ticket = sample.resolved_ticket
    ticket.status = TicketStatus.IN_PROGRESS
    ticket.resolved_at = None
    ticket.solution = None
    sample.session.flush()

    report = get_report_metrics(
        sample.session, sample.admin, ReportFilters(period="7"), today=TODAY,
    )
    assert (report.total, report.in_progress, report.resolved) == (5, 2, 1)
    assert report.mean_resolution_hours == 6.0


def test_report_uses_current_assignee_and_priority(sample: DashboardSample) -> None:
    reassigned = sample.session.scalars(
        select(Ticket).where(
            Ticket.assignee_id == sample.technician.id, Ticket.status == TicketStatus.IN_PROGRESS,
        )
    ).one()
    reassigned.assignee_id = sample.other_technician.id
    reassigned.priority = TicketPriority.CRITICAL
    sample.session.flush()

    report = get_report_metrics(
        sample.session, sample.admin, ReportFilters(period="7"), today=TODAY,
    )
    assert report.critical == 3
    assert {row.technician_id: row.total for row in report.by_technician} == {
        None: 1, sample.technician.id: 1, sample.other_technician.id: 3,
    }


def test_overview_applies_the_same_ticket_scope_and_counts_resolutions_by_local_day(
    sample: DashboardSample,
) -> None:
    admin = get_overview_metrics(sample.session, sample.admin, today=TODAY)
    assert (admin.total, admin.opened, admin.in_progress, admin.resolved_today) == (7, 2, 1, 3)

    employee = get_overview_metrics(sample.session, sample.employee, today=TODAY)
    assert (employee.total, employee.opened, employee.in_progress) == (4, 1, 1)
    assert employee.resolved_today == 2
    assert {row.status for row in employee.by_status} == {
        TicketStatus.OPEN, TicketStatus.IN_PROGRESS, TicketStatus.RESOLVED, TicketStatus.CLOSED,
    }

    technician = get_overview_metrics(sample.session, sample.other_technician, today=TODAY)
    assert (technician.total, technician.opened, technician.in_progress) == (4, 2, 0)
    assert technician.resolved_today == 1
    assert {row.status: row.total for row in technician.by_status} == {
        TicketStatus.OPEN: 2, TicketStatus.WAITING_USER: 1, TicketStatus.CLOSED: 1,
    }

    other_day = get_overview_metrics(sample.session, sample.admin, today=date(2026, 12, 10))
    assert other_day.resolved_today == 0


def test_sla_card_counts_only_visible_active_tickets(sample: DashboardSample) -> None:
    session = sample.session
    now = datetime(2026, 12, 12, 15, tzinfo=UTC)
    ready, working, waiting, *_, assigned = session.scalars(select(Ticket).order_by(Ticket.id))
    ready.created_at = now - timedelta(minutes=12)  # Exactly 20% left, unassigned.
    working.created_at = now - timedelta(hours=2)
    working.first_response_at = working.created_at + timedelta(hours=1)
    waiting.created_at = now - timedelta(hours=6)
    waiting.first_response_at = waiting.created_at + timedelta(hours=4, microseconds=1)
    assigned.status = TicketStatus.WAITING_THIRD_PARTY
    assigned.created_at = now - timedelta(hours=10)
    assigned.first_response_at = assigned.created_at + timedelta(hours=2)
    session.flush()

    def metrics(user: User):
        return get_overview_metrics(session, user, at=now).sla

    assert metrics(sample.admin).model_dump() == {"active": 4, "on_time": 2, "percentage": 50}
    assert metrics(sample.technician).model_dump() == {"active": 2, "on_time": 1, "percentage": 50}
    assert metrics(sample.other_technician).model_dump() == {
        "active": 3, "on_time": 1, "percentage": 33,
    }
    assert metrics(sample.employee) is None

    ready.assignee_id = working.assignee_id = sample.other_technician.id
    session.flush()
    assert metrics(sample.technician).model_dump() == {
        "active": 0, "on_time": 0, "percentage": None,
    }
    assert metrics(sample.other_technician) == metrics(sample.admin)


def test_report_access_is_restricted_to_administrators(sample: DashboardSample) -> None:
    for user in (sample.employee, sample.technician):
        with pytest.raises(TicketActionError) as error:
            get_report_metrics(sample.session, user, ReportFilters(), today=TODAY)
        assert error.value.reason is TicketErrorReason.FORBIDDEN


def test_overview_filters_before_limiting_and_breaks_timestamp_ties(
    sample: DashboardSample,
) -> None:
    session = sample.session
    instant = datetime(2026, 12, 15, 12, tzinfo=UTC)
    tickets = [
        Ticket(
            title=f"Simultâneo {index}", description="Teste de ordenação",
            category_id=sample.category.id, requester_id=sample.employee.id,
            priority=TicketPriority.MEDIUM, created_at=instant,
        )
        for index in range(9)
    ]
    session.add_all(tickets)
    session.flush()
    for ticket in tickets:
        # Equal timestamps and IDs across both sources force the event type tie-break.
        creation = TicketEvent(
            id=ticket.id, ticket_id=ticket.id, author_id=sample.employee.id,
            event_type=TicketEventType.CREATED, visibility=TicketEventVisibility.PUBLIC,
            new_values={"status": "OPEN"}, created_at=instant,
        )
        comment = TicketComment(
            id=ticket.id, ticket_id=ticket.id, author_id=sample.employee.id,
            content="Público", visibility=TicketCommentVisibility.PUBLIC, created_at=instant,
        )
        session.add_all([creation, comment])
    for index in range(16):
        note = TicketComment(
            id=tickets[-1].id + index + 1, ticket_id=tickets[-1].id, author_id=sample.admin.id,
            content="Triagem", visibility=TicketCommentVisibility.INTERNAL,
            created_at=instant + timedelta(seconds=1),
        )
        session.add(note)
    session.flush()

    for user in (sample.employee, sample.technician):
        overview = get_dashboard_overview(session, user)
        assert [item.public_id for item in overview.recent_tickets] == [
            ticket.public_id for ticket in tickets[-1:-8:-1]
        ]
        assert [(item.public_id, item.event_type) for item in overview.recent_activity] == [
            (ticket.public_id, kind)
            for ticket in tickets[-1:-9:-1]
            for kind in ("COMMENT", "CREATED")
        ]
    admin = get_dashboard_overview(session, sample.admin)
    assert [item.event_type for item in admin.recent_activity] == ["NOTE"] * 16


def test_dashboard_queries_do_not_multiply_per_ticket(sample: DashboardSample) -> None:
    session = sample.session
    session.add_all(
        TicketComment(
            ticket_id=ticket_id, author_id=sample.admin.id, content="Atualização",
            visibility=TicketCommentVisibility.PUBLIC,
        )
        for ticket_id in session.scalars(select(Ticket.id))
    )
    session.flush()
    queries = 0

    def count_query(*args) -> None:
        nonlocal queries
        queries += 1

    connection = session.connection()
    event.listen(connection, "before_cursor_execute", count_query)
    try:
        overview = get_dashboard_overview(session, sample.admin)
        assert len(overview.recent_tickets) == len(overview.recent_activity) == 7
        assert queries <= 3
        queries = 0
        report = get_report_metrics(session, sample.admin, ReportFilters(period="all"))
        assert report.total == 7
        assert queries == 1
    finally:
        event.remove(connection, "before_cursor_execute", count_query)


@pytest.mark.parametrize("invalid", [{"period": "8"}, {"category_id": 0}, {"technician": "all"}])
def test_report_rejects_invalid_filters(invalid: dict) -> None:
    with pytest.raises(ValidationError):
        ReportFilters.model_validate(invalid)
