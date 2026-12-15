from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models import Category, Notification, Ticket, UserRole
from app.schemas.user import UserCreate
from app.services.users import create_user
from tests.conftest import migrated_test_database, upgrade_test_database


def test_upgrade_preserves_existing_tickets_and_calculates_sla(password: str) -> None:
    opened = datetime(2025, 12, 31, 23, 50, tzinfo=UTC)
    minutes = {
        "LOW": (480, 2880),
        "MEDIUM": (240, 1440),
        "HIGH": (60, 480),
        "CRITICAL": (15, 240),
    }
    with migrated_test_database("7c77f6062b23") as engine:
        with Session(engine) as session, session.begin():
            requester = create_user(session, UserCreate(
                name="Solicitante", email="migration@example.com",
                role=UserRole.EMPLOYEE, password=password,
            ))
            category = Category(name="Rede")
            session.add(category)
            session.flush()
            # Use the old schema here so the ORM does not request the new SLA columns.
            insert_ticket = text("""
                INSERT INTO tickets
                    (title, description, category_id, requester_id, priority, created_at)
                VALUES ('Rede', 'Conexão instável', :category, :requester, :priority, :opened)
                RETURNING public_id
            """)
            codes = {}
            for priority in minutes:
                code = session.scalar(insert_ticket, {
                    "category": category.id, "requester": requester.id,
                    "priority": priority, "opened": opened,
                })
                codes[priority] = code

        upgrade_test_database(engine)

        with Session(engine) as session:
            tickets = session.scalars(select(Ticket)).all()
            assert len(tickets) == len(minutes)
            assert {ticket.priority.value: ticket.public_id for ticket in tickets} == codes
            for ticket in tickets:
                first, resolution = minutes[ticket.priority.value]
                assert ticket.created_at == opened
                assert ticket.first_response_due_at == opened + timedelta(minutes=first)
                assert ticket.resolution_due_at == opened + timedelta(minutes=resolution)
            assert session.scalar(select(func.count()).select_from(Notification)) == 0
