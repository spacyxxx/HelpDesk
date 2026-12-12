from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

import pytest
from sqlalchemy import select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.models import Category, Notification, Ticket, TicketPriority, TicketStatus, UserRole
from app.schemas.user import UserCreate
from app.services.notification_delivery import notify_pending_sla
from app.services.users import create_user
from tests.conftest import migrated_test_database

OPENED = datetime(2026, 12, 11, 9, 0, 0, 123456, tzinfo=UTC)
TICK = timedelta(microseconds=1)


@pytest.fixture(scope="module")
def alert_db() -> Iterator[Engine]:
    # The periodic check scans every active ticket, including in the concurrent test.
    with migrated_test_database() as engine:
        yield engine


@pytest.fixture(scope="module")
def recipients(alert_db: Engine, password: str) -> dict[UserRole, int]:
    with Session(alert_db) as session, session.begin():
        return {
            role: create_user(session, UserCreate(
                name=role.value, email=f"{role.value}@example.com", role=role, password=password,
            )).id
            for role in UserRole
        }


@pytest.fixture(scope="module")
def category_id(alert_db: Engine) -> int:
    with Session(alert_db) as session, session.begin():
        category = Category(name="Notificações de SLA")
        session.add(category)
        session.flush()
        return category.id


@pytest.fixture
def ticket(recipients: dict[UserRole, int], category_id: int) -> Ticket:
    return Ticket(
        title="Prazos de atendimento", description="Verificar alertas",
        category_id=category_id, requester_id=recipients[UserRole.EMPLOYEE],
        assignee_id=recipients[UserRole.TECHNICIAN], priority=TicketPriority.CRITICAL,
        created_at=OPENED,
    )


def _alerts(session: Session, ticket: Ticket) -> Counter[tuple[int, str]]:
    rows = session.execute(
        select(Notification.recipient_id, Notification.kind)
        .where(Notification.ticket_id == ticket.id)
    )
    return Counter((recipient, kind.value) for recipient, kind in rows)


@pytest.mark.parametrize("priority", list(TicketPriority))
@pytest.mark.parametrize("milestone", ["RESPONSE", "RESOLUTION"])
def test_delivery_at_warning_and_breach_boundaries(
    alert_db, recipients, ticket, priority, milestone,
) -> None:
    ticket.priority = priority
    if milestone == "RESOLUTION":
        ticket.status = TicketStatus.WAITING_USER
        ticket.first_response_at = OPENED + timedelta(minutes=1)

    with Session(alert_db) as session:
        session.add(ticket)
        session.flush()
        due = (
            ticket.first_response_due_at if milestone == "RESPONSE"
            else ticket.resolution_due_at
        )
        warning = due - (due - OPENED) / 5
        staff = [recipients[UserRole.ADMIN], recipients[UserRole.TECHNICIAN]]
        at_risk = Counter((user, f"{milestone}_AT_RISK") for user in staff)
        breached = Counter((user, f"{milestone}_BREACHED") for user in staff)

        notify_pending_sla(session, warning - TICK)
        assert not _alerts(session, ticket)
        notify_pending_sla(session, warning)
        assert _alerts(session, ticket) == at_risk
        notify_pending_sla(session, due)
        assert _alerts(session, ticket) == at_risk
        notify_pending_sla(session, due + TICK)
        notify_pending_sla(session, due + TICK)
        assert _alerts(session, ticket) == at_risk + breached


@pytest.mark.parametrize("status", [TicketStatus.RESOLVED, TicketStatus.CLOSED])
def test_finished_milestones_do_not_generate_late_alerts(alert_db, ticket, status) -> None:
    ticket.status = status
    ticket.first_response_at = OPENED + timedelta(minutes=16)
    ticket.resolved_at = OPENED + timedelta(hours=5)
    ticket.solution = "Serviço restabelecido"
    with Session(alert_db) as session:
        session.add(ticket)
        session.flush()
        notify_pending_sla(session, OPENED + timedelta(days=1))
        assert not _alerts(session, ticket)


def test_resolution_alert_survives_priority_changes_and_reopening(
    alert_db, recipients, ticket,
) -> None:
    ticket.status = TicketStatus.WAITING_THIRD_PARTY
    ticket.first_response_at = OPENED + timedelta(minutes=20)
    ticket.priority = TicketPriority.LOW
    with Session(alert_db) as session:
        session.add(ticket)
        session.flush()
        now = OPENED + timedelta(hours=5)
        notify_pending_sla(session, now)
        assert not _alerts(session, ticket)

        # The response was late under CRITICAL but is already complete.
        ticket.priority = TicketPriority.CRITICAL
        session.flush()
        notify_pending_sla(session, now)
        expected = Counter({
            (recipients[UserRole.ADMIN], "RESOLUTION_BREACHED"): 1,
            (recipients[UserRole.TECHNICIAN], "RESOLUTION_BREACHED"): 1,
        })
        assert _alerts(session, ticket) == expected
        ticket.status = TicketStatus.RESOLVED
        ticket.solution = "Corrigido"
        ticket.resolved_at = now
        session.flush()
        ticket.status = TicketStatus.IN_PROGRESS
        ticket.solution = None
        ticket.resolved_at = None
        session.flush()
        notify_pending_sla(session, now + timedelta(hours=1))
        assert _alerts(session, ticket) == expected


def test_parallel_checks_deliver_once_and_assignment_adds_only_new_recipient(
    alert_db, recipients, ticket,
) -> None:
    ticket.assignee_id = None
    with Session(alert_db, expire_on_commit=False) as session, session.begin():
        session.add(ticket)

    deadline = ticket.first_response_due_at
    ready = Barrier(2, timeout=10)

    def check() -> None:
        with Session(alert_db) as session, session.begin():
            session.execute(text("SET LOCAL statement_timeout = '10s'"))
            ready.wait()
            notify_pending_sla(session, deadline)

    with ThreadPoolExecutor(max_workers=2) as pool:
        checks = [pool.submit(check) for _ in range(2)]
        for result in checks:
            result.result()

    with Session(alert_db) as session:
        expected = Counter({(recipients[UserRole.ADMIN], "RESPONSE_AT_RISK"): 1})
        assert _alerts(session, ticket) == expected
        session.add(ticket)
        ticket.assignee_id = recipients[UserRole.TECHNICIAN]
        session.flush()
        notify_pending_sla(session, deadline)
        expected[ticket.assignee_id, "RESPONSE_AT_RISK"] = 1
        assert _alerts(session, ticket) == expected
