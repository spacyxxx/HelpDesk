from datetime import UTC, datetime

import pytest
from sqlalchemy import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Category, Ticket, TicketPriority, TicketStatus, UserRole


@pytest.fixture
def ticket(test_db, accounts):
    with Session(test_db) as session:
        category = Category(name="Hardware")
        session.add(category)
        session.flush()
        ticket = Ticket(
            title="Solicitação",
            description="Descrição do chamado",
            category_id=category.id,
            requester_id=accounts[UserRole.EMPLOYEE][0],
            priority=TicketPriority.MEDIUM,
        )
        session.add(ticket)
        session.flush()
        yield session, ticket


def test_ticket_defaults_and_public_identifier(ticket) -> None:
    session, opened = ticket
    assert opened.status is TicketStatus.OPEN
    assert opened.public_id == f"HD-{opened.id:06d}"
    assert opened.created_at.tzinfo is not None
    assert opened.updated_at == opened.created_at
    assert opened.assignee_id is None

    larger_id = 1_000_000
    public_id = session.scalar(
        insert(Ticket)
        .values(
            id=larger_id,
            title="Outro chamado",
            description="Descrição",
            category_id=opened.category_id,
            requester_id=opened.requester_id,
            priority=TicketPriority.LOW,
        )
        .returning(Ticket.public_id)
    )
    assert public_id == f"HD-{larger_id}"


@pytest.mark.parametrize(
    ("changes", "constraint"),
    [
        ({"category_id": -1}, "tickets_category_id_fkey"),
        ({"requester_id": -1}, "tickets_requester_id_fkey"),
        ({"assignee_id": -1}, "tickets_assignee_id_fkey"),
        ({"priority": "URGENT"}, "ck_tickets_priority"),
        ({"status": "UNKNOWN"}, "ck_tickets_status"),
        ({"status": "RESOLVED", "solution": "Solução"}, "ck_tickets_resolution"),
        (
            {"status": "CLOSED", "solution": "\t\n", "resolved_at": datetime.now(UTC)},
            "ck_tickets_resolution",
        ),
    ],
)
def test_database_rejects_invalid_ticket(ticket, changes, constraint) -> None:
    session, opened = ticket
    for name, value in changes.items():
        setattr(opened, name, value)
    with pytest.raises(IntegrityError) as error:
        session.flush()
    assert error.value.orig.diag.constraint_name == constraint


def test_database_rejects_duplicate_category_names(ticket) -> None:
    session, _ = ticket
    session.add(Category(name="hardware"))
    with pytest.raises(IntegrityError) as error:
        session.flush()
    assert error.value.orig.diag.constraint_name == "uq_categories_name_lower"
