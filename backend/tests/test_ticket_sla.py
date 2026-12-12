from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
from sqlalchemy import select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.models import Category, Ticket, TicketPriority, TicketStatus, UserRole
from app.services.sla import ticket_sla_states


@pytest.fixture(scope="module")
def category_id(test_db: Engine) -> int:
    with Session(test_db) as session, session.begin():
        category = Category(name="Prazos de SLA")
        session.add(category)
        session.flush()
        return category.id


@pytest.mark.parametrize(
    ("priority", "response_minutes", "resolution_hours"),
    [
        (TicketPriority.CRITICAL, 15, 4),
        (TicketPriority.HIGH, 60, 8),
        (TicketPriority.MEDIUM, 240, 24),
        (TicketPriority.LOW, 480, 48),
    ],
)
def test_elapsed_deadlines_across_clock_change(
    test_db, category_id, accounts, priority, response_minutes, resolution_hours
) -> None:
    # Sunday, five minutes before the local clock skips an hour.
    opened = datetime(2026, 3, 8, 6, 55, 0, 123456, tzinfo=UTC)
    with Session(test_db) as session:
        session.execute(text("SET LOCAL TIME ZONE 'America/New_York'"))
        ticket = Ticket(
            title="Fim de semana",
            description="Mudança de horário",
            category_id=category_id,
            requester_id=accounts[UserRole.EMPLOYEE][0],
            priority=priority,
            created_at=opened,
        )
        session.add(ticket)
        session.flush()
        session.refresh(ticket)
        assert ticket.first_response_due_at == opened + timedelta(minutes=response_minutes)
        assert ticket.resolution_due_at == opened + timedelta(hours=resolution_hours)


def _read_ticket(engine: Engine, public_id: str) -> Ticket:
    with Session(engine) as session:
        return session.scalars(select(Ticket).where(Ticket.public_id == public_id)).one()


@pytest.mark.parametrize(
    ("milestone", "minutes"),
    [("first_response", 15), ("resolution", 240)],
)
def test_sla_boundaries_to_the_microsecond(
    test_db, category_id, accounts, milestone, minutes
) -> None:
    opened = datetime(2026, 12, 11, 12, 0, 0, 123456, tzinfo=UTC)
    due = opened + timedelta(minutes=minutes)
    alert = due - timedelta(minutes=minutes / 5)
    tick = timedelta(microseconds=1)
    with Session(test_db) as session:
        session.execute(text("SET LOCAL TIME ZONE 'Asia/Tokyo'"))
        ticket = Ticket(
            title="Limites do SLA", description="Teste", category_id=category_id,
            requester_id=accounts[UserRole.EMPLOYEE][0], priority=TicketPriority.CRITICAL,
            created_at=opened,
        )
        session.add(ticket)
        session.flush()

        def state(at: datetime) -> str:
            response, resolution = ticket_sla_states(at)
            field = response if milestone == "first_response" else resolution
            return session.scalar(select(field).where(Ticket.id == ticket.id))

        assert state(alert - tick) == "ON_TIME"
        assert state(alert) == state(due) == "AT_RISK"
        assert state(due + tick) == "BREACHED"
        ticket.assignee_id = accounts[UserRole.TECHNICIAN][0]
        ticket.status = TicketStatus.IN_PROGRESS
        field = "first_response_at"
        if milestone == "resolution":
            ticket.first_response_at = opened + timedelta(minutes=10)
            ticket.status = TicketStatus.RESOLVED
            ticket.solution = "Restabelecido"
            field = "resolved_at"
        setattr(ticket, field, due)
        session.flush()
        assert state(due + timedelta(days=2)) == "ON_TIME"
        setattr(ticket, field, due + tick)
        session.flush()
        assert state(due + timedelta(days=2)) == "BREACHED"


@pytest.mark.anyio
async def test_late_response_outweighs_on_time_resolution_after_priority_change(
    client, test_db, category_id, accounts, authorization
) -> None:
    opened = datetime.now(UTC) - timedelta(hours=3)
    with Session(test_db) as session, session.begin():
        ticket = Ticket(
            title="Reclassificação", description="Teste", category_id=category_id,
            requester_id=accounts[UserRole.EMPLOYEE][0],
            assignee_id=accounts[UserRole.TECHNICIAN][0],
            priority=TicketPriority.MEDIUM, created_at=opened, status=TicketStatus.RESOLVED,
            first_response_at=opened + timedelta(minutes=20),
            resolved_at=opened + timedelta(hours=2), solution="Restabelecido",
        )
        session.add(ticket)
        session.flush()
        path = f"/tickets/{ticket.public_id}"
    admin = authorization[UserRole.ADMIN]
    previous = await client.get(path, headers=admin)
    assert previous.json()["sla"]["state"] == "ON_TIME"
    changed = await client.patch(f"{path}/priority", headers=admin, json={"priority": "CRITICAL"})
    assert changed.status_code == 200
    sla = changed.json()["sla"]
    assert sla["state"] == sla["first_response"]["state"] == "BREACHED"
    assert sla["resolution"]["state"] == "ON_TIME"
    first_due = datetime.fromisoformat(sla["first_response"]["due_at"])
    assert first_due == opened + timedelta(minutes=15)
    assert datetime.fromisoformat(sla["resolution"]["due_at"]) == opened + timedelta(hours=4)
    reread = await client.get(path, headers=authorization[UserRole.TECHNICIAN])
    assert reread.json()["sla"] == sla


@pytest.mark.anyio
async def test_reopening_only_restarts_evaluation_of_resolution(
    client, test_db, category_id, accounts, authorization
) -> None:
    opened = datetime.now(UTC) - timedelta(hours=25)
    with Session(test_db) as session, session.begin():
        ticket = Ticket(
            title="Reabertura", description="Teste", category_id=category_id,
            requester_id=accounts[UserRole.EMPLOYEE][0],
            assignee_id=accounts[UserRole.TECHNICIAN][0],
            priority=TicketPriority.MEDIUM, created_at=opened, status=TicketStatus.RESOLVED,
            first_response_at=opened + timedelta(hours=1),
            resolved_at=opened + timedelta(hours=2), solution="Restabelecido",
        )
        session.add(ticket)
        session.flush()
        path = f"/tickets/{ticket.public_id}"

    admin = authorization[UserRole.ADMIN]
    previous = (await client.get(path, headers=admin)).json()["sla"]
    assert previous["state"] == "ON_TIME"
    reopened = await client.patch(
        f"{path}/status", headers=admin, json={"status": "IN_PROGRESS"}
    )
    assert reopened.status_code == 200
    current = reopened.json()["sla"]
    assert current["first_response"] == previous["first_response"]
    assert current["resolution"]["due_at"] == previous["resolution"]["due_at"]
    assert current["state"] == current["resolution"]["state"] == "BREACHED"


@pytest.mark.anyio
async def test_opening_and_triage_keep_deadlines_under_server_control(
    client, test_db, category_id, accounts, authorization
) -> None:
    employee = authorization[UserRole.EMPLOYEE]
    admin = authorization[UserRole.ADMIN]
    technician = authorization[UserRole.TECHNICIAN]
    data = {"title": "Abertura", "description": "Triagem", "category_id": category_id}
    invalid = await client.post(
        "/tickets", headers=employee, json={**data, "first_response_due_at": "2030-01-01T00:00Z"}
    )
    assert invalid.status_code == 422
    response = await client.post("/tickets", headers=employee, json=data)
    assert response.status_code == 201
    public_id = response.json()["public_id"]
    path = f"/tickets/{public_id}"
    opened = datetime.fromisoformat(response.json()["created_at"])
    ticket = _read_ticket(test_db, public_id)
    assert ticket.priority == TicketPriority.MEDIUM
    assert ticket.first_response_due_at == opened + timedelta(hours=4)
    assert ticket.resolution_due_at == opened + timedelta(hours=24)

    assigned = await client.patch(
        f"{path}/assignment", headers=admin,
        json={"technician_id": accounts[UserRole.TECHNICIAN][0]},
    )
    assert assigned.status_code == 200
    for endpoint in ("comments", "notes"):
        posted = await client.post(
            f"{path}/{endpoint}", headers=technician, json={"content": "Triagem"}
        )
        assert posted.status_code == 201
    diagnosis = await client.patch(
        f"{path}/diagnosis", headers=technician, json={"diagnosis": "Causa identificada"}
    )
    assert diagnosis.status_code == 200
    forbidden = await client.patch(
        f"{path}/priority", headers=technician, json={"priority": "HIGH"}
    )
    assert forbidden.status_code == 403
    invalid = await client.patch(
        f"{path}/priority", headers=admin,
        json={"priority": "HIGH", "resolution_due_at": "2030-01-01T00:00Z"},
    )
    assert invalid.status_code == 422
    after = _read_ticket(test_db, public_id)
    assert after.first_response_at is None and after.resolved_at is None
    assert after.first_response_due_at == ticket.first_response_due_at
    assert after.resolution_due_at == ticket.resolution_due_at


@pytest.mark.anyio
async def test_priority_after_resolution_and_reopening_past_deadline(
    client, test_db, category_id, authorization
) -> None:
    employee = authorization[UserRole.EMPLOYEE]
    technician = authorization[UserRole.TECHNICIAN]
    admin = authorization[UserRole.ADMIN]
    response = await client.post(
        "/tickets", headers=employee,
        json={"title": "Prazos", "description": "Reabertura", "category_id": category_id},
    )
    assert response.status_code == 201
    public_id = response.json()["public_id"]
    path = f"/tickets/{public_id}"
    opened = datetime.fromisoformat(response.json()["created_at"])
    first = opened + timedelta(minutes=15)
    resolution = opened + timedelta(hours=4)

    async def transition(headers, status: str, **fields) -> Ticket:
        result = await client.patch(
            f"{path}/status", headers=headers, json={"status": status, **fields}
        )
        assert result.status_code == 200
        return _read_ticket(test_db, public_id)

    with patch("app.services.tickets.datetime") as clock:
        clock.now.return_value = first
        claimed = await client.post(f"{path}/claim", headers=technician)
        assert claimed.status_code == 200
        for status in ("WAITING_USER", "IN_PROGRESS", "WAITING_THIRD_PARTY", "IN_PROGRESS"):
            clock.now.return_value += timedelta(minutes=30)
            ticket = await transition(technician, status)
            assert ticket.first_response_at == first
            assert ticket.first_response_due_at == opened + timedelta(hours=4)
            assert ticket.resolution_due_at == opened + timedelta(hours=24)

        clock.now.return_value = resolution
        resolved = await transition(technician, "RESOLVED", solution="Solução inicial")
        assert resolved.resolved_at == resolution
        assert resolved.resolution_due_at == opened + timedelta(hours=24)
        changed = await client.patch(
            f"{path}/priority", headers=admin, json={"priority": "CRITICAL"}
        )
        assert changed.status_code == 200
        critical = _read_ticket(test_db, public_id)
        assert critical.first_response_at == critical.first_response_due_at == first
        assert critical.resolved_at == critical.resolution_due_at == resolution

        clock.now.return_value = resolution + timedelta(microseconds=1)
        reopened = await transition(employee, "IN_PROGRESS")
        assert reopened.first_response_at == reopened.first_response_due_at == first
        assert reopened.resolved_at is None
        assert reopened.resolution_due_at == resolution < clock.now.return_value
        await transition(technician, "RESOLVED", solution="Solução definitiva")
        closed = await transition(employee, "CLOSED")
        assert closed.first_response_at == closed.first_response_due_at == first
        assert closed.resolved_at == clock.now.return_value
        assert closed.resolution_due_at == resolution
