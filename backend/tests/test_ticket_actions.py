import asyncio
from datetime import datetime, timedelta

import pytest
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.models import (
    Category,
    Ticket,
    TicketEvent,
    TicketEventType,
    TicketEventVisibility,
    TicketPriority,
    TicketStatus,
    UserRole,
)
from app.schemas.user import UserCreate
from app.services.auth import create_access_token
from app.services.users import create_user

pytestmark = pytest.mark.anyio


@pytest.fixture(scope="module")
def second_technician(test_db, password) -> int:
    with Session(test_db) as session, session.begin():
        user = create_user(
            session,
            UserCreate(
                name="Técnico de reatribuição", email="reassignment@example.com",
                role=UserRole.TECHNICIAN, password=password,
            ),
        )
        return user.id


@pytest.fixture(scope="module")
def category_id(test_db) -> int:
    with Session(test_db) as session, session.begin():
        category = Category(name="Ações de atendimento")
        session.add(category)
        session.flush()
        return category.id


@pytest.fixture
def ticket_path(test_db, category_id, accounts) -> str:
    with Session(test_db) as session, session.begin():
        ticket = Ticket(
            title="Chamado para atendimento",
            description="Descrição",
            category_id=category_id,
            requester_id=accounts[UserRole.EMPLOYEE][0],
            priority=TicketPriority.MEDIUM,
        )
        session.add(ticket)
        session.flush()
        return f"/tickets/{ticket.public_id}"


async def test_assignment_priority_and_diagnosis(
    client, authorization, accounts, test_db, ticket_path, second_technician, jwt_secret
) -> None:
    admin = authorization[UserRole.ADMIN]
    technician = authorization[UserRole.TECHNICIAN]
    technician_id = accounts[UserRole.TECHNICIAN][0]
    assignment = f"{ticket_path}/assignment"
    diagnosis = f"{ticket_path}/diagnosis"

    response = await client.patch(
        assignment, headers=technician, json={"technician_id": technician_id}
    )
    assert response.status_code == 403
    response = await client.patch(
        assignment, headers=admin, json={"technician_id": accounts[UserRole.EMPLOYEE][0]}
    )
    assert response.status_code == 422
    response = await client.patch(assignment, headers=admin, json={"technician_id": technician_id})
    assert response.status_code == 200
    assert response.json()["assignee_id"] == technician_id
    assert response.json()["status"] == "OPEN"
    assert response.json()["first_response_at"] is None
    response = await client.patch(assignment, headers=admin, json={"technician_id": technician_id})
    assert response.status_code == 200

    response = await client.patch(
        f"{ticket_path}/priority", headers=admin, json={"priority": "HIGH"}
    )
    assert response.status_code == 200 and response.json()["priority"] == "HIGH"
    response = await client.patch(
        f"{ticket_path}/priority", headers=admin, json={"priority": "HIGH"}
    )
    assert response.status_code == 200
    response = await client.patch(
        f"{ticket_path}/priority", headers=technician, json={"priority": "LOW"}
    )
    assert response.status_code == 403

    response = await client.patch(diagnosis, headers=technician, json={"diagnosis": "  Causa  "})
    assert response.status_code == 200 and response.json()["diagnosis"] == "Causa"
    employee_view = await client.get(ticket_path, headers=authorization[UserRole.EMPLOYEE])
    assert employee_view.status_code == 200
    assert not {"diagnosis", "assignee_id"} & employee_view.json().keys()

    response = await client.patch(
        assignment, headers=admin, json={"technician_id": second_technician}
    )
    assert response.status_code == 200 and response.json()["assignee_id"] == second_technician
    assert (await client.get(ticket_path, headers=technician)).status_code == 404
    new_technician = {
        "Authorization": f"Bearer {create_access_token(second_technician, jwt_secret)}"
    }
    response = await client.patch(
        f"{ticket_path}/status", headers=new_technician, json={"status": "IN_PROGRESS"}
    )
    assert response.status_code == 200
    assert response.json()["first_response_at"] is not None

    with Session(test_db) as session:
        events = _ticket_events(session, ticket_path)
        assert [item.event_type for item in events] == [
            TicketEventType.ASSIGNED,
            TicketEventType.PRIORITY_CHANGED,
            TicketEventType.DIAGNOSIS_CHANGED,
            TicketEventType.REASSIGNED,
            TicketEventType.STATUS_CHANGED,
        ]
        assigned, priority, diagnosis, reassigned, started = events
        assert [item.author_id for item in events] == [
            accounts[UserRole.ADMIN][0],
            accounts[UserRole.ADMIN][0],
            technician_id,
            accounts[UserRole.ADMIN][0],
            second_technician,
        ]
        assert [item.visibility for item in events] == [
            TicketEventVisibility.INTERNAL,
            TicketEventVisibility.PUBLIC,
            TicketEventVisibility.INTERNAL,
            TicketEventVisibility.INTERNAL,
            TicketEventVisibility.PUBLIC,
        ]
        assert assigned.previous_values == {"assignee_id": None}
        assert assigned.new_values == {"assignee_id": technician_id}
        assert priority.previous_values == {"priority": "MEDIUM"}
        assert priority.new_values == {"priority": "HIGH"}
        assert diagnosis.previous_values == {"diagnosis": None}
        assert diagnosis.new_values == {"diagnosis": "Causa"}
        assert reassigned.previous_values == {"assignee_id": technician_id}
        assert reassigned.new_values == {"assignee_id": second_technician}
        assert started.previous_values == {"status": "OPEN", "first_response_at": None}
        assert started.new_values["status"] == "IN_PROGRESS"
        assert datetime.fromisoformat(started.new_values["first_response_at"]) == (
            datetime.fromisoformat(response.json()["first_response_at"])
        )


def _ticket_events(session: Session, ticket_path: str) -> list[TicketEvent]:
    return list(session.scalars(
        select(TicketEvent)
        .join(Ticket, Ticket.id == TicketEvent.ticket_id)
        .where(Ticket.public_id == ticket_path.rsplit("/", 1)[-1])
        .order_by(TicketEvent.id)
    ))


async def test_two_technicians_cannot_claim_same_ticket(
    client, authorization, accounts, test_db, ticket_path, second_technician, jwt_secret
) -> None:
    technician_id = accounts[UserRole.TECHNICIAN][0]
    first = authorization[UserRole.TECHNICIAN]
    second = {"Authorization": f"Bearer {create_access_token(second_technician, jwt_secret)}"}
    claim = f"{ticket_path}/claim"
    response = await client.post(claim, headers=authorization[UserRole.EMPLOYEE])
    assert response.status_code == 403
    competing = await asyncio.gather(
        client.post(claim, headers=first),
        client.post(claim, headers=second),
    )
    assert sorted(response.status_code for response in competing) == [200, 404]
    winner = competing[0] if competing[0].status_code == 200 else competing[1]
    assert winner.json()["assignee_id"] in {technician_id, second_technician}
    assert winner.json()["status"] == "IN_PROGRESS"
    assert winner.json()["first_response_at"] is not None

    with Session(test_db) as session:
        ticket = session.scalar(
            select(Ticket).where(Ticket.public_id == winner.json()["public_id"])
        )
        assert ticket is not None
        assert ticket.assignee_id == winner.json()["assignee_id"]
        assert ticket.status == TicketStatus.IN_PROGRESS
        assignment, started = _ticket_events(session, ticket_path)
        assert assignment.event_type == TicketEventType.ASSIGNED
        assert assignment.visibility == TicketEventVisibility.INTERNAL
        assert assignment.author_id == ticket.assignee_id
        assert assignment.new_values == {"assignee_id": ticket.assignee_id}
        assert started.event_type == TicketEventType.STATUS_CHANGED
        assert started.visibility == TicketEventVisibility.PUBLIC
        assert started.author_id == ticket.assignee_id
        assert started.new_values == {
            "status": "IN_PROGRESS", "first_response_at": ticket.first_response_at.isoformat()
        }


@pytest.mark.parametrize("waiting_status", ["WAITING_USER", "WAITING_THIRD_PARTY"])
async def test_reassignment_during_wait_preserves_sla_and_moves_access(
    client, authorization, ticket_path, second_technician, jwt_secret, waiting_status
) -> None:
    first = authorization[UserRole.TECHNICIAN]
    second = {"Authorization": f"Bearer {create_access_token(second_technician, jwt_secret)}"}
    status = f"{ticket_path}/status"
    claimed = await client.post(f"{ticket_path}/claim", headers=first)
    assert claimed.status_code == 200
    waiting = await client.patch(status, headers=first, json={"status": waiting_status})
    assert waiting.status_code == 200

    transferred = await client.patch(
        f"{ticket_path}/assignment", headers=authorization[UserRole.ADMIN],
        json={"technician_id": second_technician},
    )
    assert transferred.status_code == 200
    assert transferred.json()["status"] == waiting_status
    assert transferred.json()["assignee_id"] == second_technician

    resume = {"status": "IN_PROGRESS"}
    denied = await client.patch(status, headers=first, json=resume)
    assert denied.status_code == 404
    resumed = await client.patch(status, headers=second, json=resume)
    assert resumed.status_code == 200
    assert resumed.json()["status"] == "IN_PROGRESS"
    for response in (transferred, resumed):
        detail = response.json()
        assert detail["first_response_at"] == claimed.json()["first_response_at"]
        for milestone in ("first_response", "resolution"):
            assert detail["sla"][milestone]["due_at"] == claimed.json()["sla"][milestone]["due_at"]

    history = await client.get(f"{ticket_path}/history", headers=second)
    assert history.status_code == 200
    latest, reassigned = history.json()[:2]
    assert latest["previous_values"] == {"status": waiting_status}
    assert latest["new_values"] == resume
    assert reassigned["event_type"] == "REASSIGNED"


@pytest.mark.parametrize(
    ("reopen_role", "close_role"),
    [(UserRole.EMPLOYEE, UserRole.ADMIN), (UserRole.ADMIN, UserRole.EMPLOYEE)],
)
async def test_wait_resume_resolve_reopen_and_close(
    client, authorization, accounts, test_db, ticket_path, reopen_role, close_role
) -> None:
    technician = authorization[UserRole.TECHNICIAN]
    employee = authorization[UserRole.EMPLOYEE]
    status_path = f"{ticket_path}/status"

    async def change(headers, target, **fields):
        return await client.patch(status_path, headers=headers, json={"status": target, **fields})

    response = await client.patch(
        f"{ticket_path}/diagnosis", headers=technician, json={"diagnosis": "Causa"}
    )
    assert response.status_code == 403
    claimed = await client.post(f"{ticket_path}/claim", headers=technician)
    assert claimed.status_code == 200
    first_response = claimed.json()["first_response_at"]
    assert (await change(employee, "WAITING_USER")).status_code == 403
    assert (await change(employee, "CLOSED")).status_code == 409
    assert (await change(technician, "RESOLVED")).status_code == 422
    assert (await change(technician, "RESOLVED", solution=" \t ")).status_code == 422
    assert (await change(technician, "WAITING_USER")).status_code == 200
    assert (await change(technician, "RESOLVED", solution="Solução")).status_code == 409
    assert (await change(technician, "IN_PROGRESS")).status_code == 200
    assert (await change(technician, "WAITING_THIRD_PARTY")).status_code == 200
    assert (await change(technician, "IN_PROGRESS")).status_code == 200

    resolved = await change(technician, "RESOLVED", solution="  Reiniciei o serviço  ")
    assert resolved.status_code == 200
    assert resolved.json()["solution"] == "Reiniciei o serviço"
    assert resolved.json()["resolved_at"] is not None
    assert (await change(technician, "CLOSED")).status_code == 403
    reopened = await change(authorization[reopen_role], "IN_PROGRESS")
    assert reopened.status_code == 200
    assert reopened.json()["solution"] is None and reopened.json()["resolved_at"] is None
    assert reopened.json()["first_response_at"] == first_response
    assert (
        await change(technician, "RESOLVED", solution="Corrigi a configuração")
    ).status_code == 200
    closed = await change(authorization[close_role], "CLOSED")
    assert closed.status_code == 200
    assert closed.json()["status"] == "CLOSED"
    assert closed.json()["solution"] == "Corrigi a configuração"
    assert (await change(technician, "IN_PROGRESS")).status_code == 409
    response = await client.patch(
        f"{ticket_path}/priority", headers=authorization[UserRole.ADMIN], json={"priority": "LOW"}
    )
    assert response.status_code == 409

    with Session(test_db) as session:
        events = _ticket_events(session, ticket_path)
        assert [item.new_values["status"] for item in events[1:]] == [
            "IN_PROGRESS", "WAITING_USER", "IN_PROGRESS", "WAITING_THIRD_PARTY",
            "IN_PROGRESS", "RESOLVED", "IN_PROGRESS", "RESOLVED", "CLOSED",
        ]
        resolution, reopening, second_resolution, closure = events[-4:]
        assert resolution.event_type == second_resolution.event_type == TicketEventType.RESOLVED
        assert resolution.previous_values == {
            "status": "IN_PROGRESS", "solution": None, "resolved_at": None
        }
        assert resolution.new_values["solution"] == "Reiniciei o serviço"
        assert datetime.fromisoformat(resolution.new_values["resolved_at"]) == (
            datetime.fromisoformat(resolved.json()["resolved_at"])
        )
        assert reopening.event_type == TicketEventType.REOPENED
        assert reopening.author_id == accounts[reopen_role][0]
        assert reopening.previous_values == resolution.new_values
        assert reopening.new_values == resolution.previous_values
        assert second_resolution.new_values["solution"] == closed.json()["solution"]
        assert closure.author_id == accounts[close_role][0]
        assert closure.previous_values == {"status": "RESOLVED"}
        assert closure.new_values == {"status": "CLOSED"}


async def test_rolls_back_ticket_and_events_when_transaction_fails(
    client, authorization, test_db, category_id, ticket_path
) -> None:
    title = "Chamado revertido junto com auditoria"

    def fail_after_event_insert(session: Session, flush_context) -> None:
        if any(isinstance(item, TicketEvent) for item in session.new):
            raise RuntimeError("Falha após inserir evento e antes do commit")

    event.listen(Session, "after_flush", fail_after_event_insert)
    try:
        with pytest.raises(RuntimeError, match="Falha após inserir evento"):
            await client.post(
                "/tickets",
                headers=authorization[UserRole.EMPLOYEE],
                json={"title": title, "description": "Descrição", "category_id": category_id},
            )
        with pytest.raises(RuntimeError, match="Falha após inserir evento"):
            await client.post(f"{ticket_path}/claim", headers=authorization[UserRole.TECHNICIAN])
        with pytest.raises(RuntimeError, match="Falha após inserir evento"):
            await client.patch(
                f"{ticket_path}/priority", headers=authorization[UserRole.ADMIN],
                json={"priority": "CRITICAL"},
            )
    finally:
        event.remove(Session, "after_flush", fail_after_event_insert)

    with Session(test_db) as session:
        assert session.scalar(select(Ticket.id).where(Ticket.title == title)) is None
        ticket = session.scalars(
            select(Ticket).where(Ticket.public_id == ticket_path.rsplit("/", 1)[-1])
        ).one()
        assert ticket.status == TicketStatus.OPEN
        assert ticket.assignee_id is None and ticket.first_response_at is None
        assert ticket.priority == TicketPriority.MEDIUM
        assert ticket.first_response_due_at == ticket.created_at + timedelta(hours=4)
        assert ticket.resolution_due_at == ticket.created_at + timedelta(hours=24)
        assert _ticket_events(session, ticket_path) == []

    history = await client.get(f"{ticket_path}/history", headers=authorization[UserRole.ADMIN])
    assert history.status_code == 200 and history.json() == []


async def test_ticket_lifecycle_through_api(client, accounts, password, test_db, category_id) -> None:
    other_email = "lifecycle-other@example.com"
    with Session(test_db) as session, session.begin():
        create_user(
            session,
            UserCreate(
                name="Outro funcionário", email=other_email,
                role=UserRole.EMPLOYEE, password=password,
            ),
        )

    async def login(email):
        response = await client.post(
            "/auth/login", json={"email": email, "password": password}
        )
        assert response.status_code == 200
        token = response.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    requester = await login(accounts[UserRole.EMPLOYEE][1])
    technician = await login(accounts[UserRole.TECHNICIAN][1])
    other_employee = await login(other_email)

    opened = await client.post(
        "/tickets", headers=requester,
        json={"title": "Impressora parada", "description": "Fila travada", "category_id": category_id},
    )
    assert opened.status_code == 201 and opened.json()["status"] == "OPEN"
    public_id = opened.json()["public_id"]
    path = f"/tickets/{public_id}"
    listing = await client.get("/tickets", headers=other_employee, params={"q": public_id})
    assert listing.status_code == 200 and listing.json() == []
    assert (await client.get(path, headers=other_employee)).status_code == 404
    assert (await client.post(f"{path}/claim", headers=technician)).status_code == 200

    resolved = await client.patch(
        f"{path}/status", headers=technician,
        json={"status": "RESOLVED", "solution": "Fila reiniciada"},
    )
    assert resolved.status_code == 200 and resolved.json()["resolved_at"] is not None
    for headers, expected in ((other_employee, 404), (requester, 200)):
        closed = await client.patch(f"{path}/status", headers=headers, json={"status": "CLOSED"})
        assert closed.status_code == expected

    detail = await client.get(path, headers=requester)
    assert detail.status_code == 200
    assert detail.json()["status"] == "CLOSED"
    assert detail.json()["solution"] == "Fila reiniciada"

    history = await client.get(f"{path}/history", headers=requester)
    assert history.status_code == 200
    assert [entry["event_type"] for entry in history.json()] == [
        "STATUS_CHANGED", "RESOLVED", "STATUS_CHANGED", "CREATED",
    ]
    assert history.json()[0]["new_values"] == {"status": "CLOSED"}
    assert history.json()[1]["new_values"]["solution"] == "Fila reiniciada"
