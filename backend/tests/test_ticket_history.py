from datetime import datetime

import pytest
from sqlalchemy.orm import Session

from app.models import Category, Ticket, TicketPriority, UserRole
from app.schemas.user import UserCreate
from app.services.auth import create_access_token
from app.services.users import create_user

pytestmark = pytest.mark.anyio


@pytest.fixture
def other_accounts(test_db, password, jwt_secret):
    with Session(test_db) as session, session.begin():
        result = {}
        for role in (UserRole.EMPLOYEE, UserRole.TECHNICIAN):
            user = create_user(
                session,
                UserCreate(
                    name=f"Outra conta {role.value}",
                    email=f"history-{role.value}@example.com",
                    role=role,
                    password=password,
                ),
            )
            token = create_access_token(user.id, jwt_secret)
            result[role] = user.id, {"Authorization": f"Bearer {token}"}
        return result


async def test_history_filters_events_and_notes_by_current_ticket_access(
    client, authorization, other_accounts
) -> None:
    employee = authorization[UserRole.EMPLOYEE]
    technician = authorization[UserRole.TECHNICIAN]
    admin = authorization[UserRole.ADMIN]
    other_technician_id, other_technician = other_accounts[UserRole.TECHNICIAN]
    _, other_employee = other_accounts[UserRole.EMPLOYEE]

    category = await client.post("/categories", headers=admin, json={"name": "Histórico"})
    assert category.status_code == 201
    opened = await client.post(
        "/tickets",
        headers=employee,
        json={
            "title": "Histórico do atendimento",
            "description": "Falha",
            "category_id": category.json()["id"],
        },
    )
    assert opened.status_code == 201
    path = f"/tickets/{opened.json()['public_id']}"
    history = f"{path}/history"

    comment = await client.post(
        f"{path}/comments", headers=employee, json={"content": "Resposta pública"}
    )
    assert comment.status_code == 201
    admin_note = await client.post(
        f"{path}/notes", headers=admin, json={"content": "Nota da triagem"}
    )
    assert admin_note.status_code == 201
    available = await client.get(history, headers=technician)
    assert available.status_code == 200
    assert [entry["event_type"] for entry in available.json()] == ["COMMENT", "CREATED"]

    assert (await client.post(f"{path}/claim", headers=technician)).status_code == 200
    diagnosis = await client.patch(
        f"{path}/diagnosis", headers=technician, json={"diagnosis": "Diagnóstico reservado"}
    )
    assert diagnosis.status_code == 200
    priority = await client.patch(f"{path}/priority", headers=admin, json={"priority": "HIGH"})
    assert priority.status_code == 200

    staff = await client.get(history, headers=admin)
    assigned = await client.get(history, headers=technician)
    assert staff.status_code == assigned.status_code == 200
    entries = staff.json()
    assert assigned.json() == entries
    assert [entry["event_type"] for entry in entries] == [
        "PRIORITY_CHANGED", "DIAGNOSIS_CHANGED", "STATUS_CHANGED", "ASSIGNED",
        "NOTE", "COMMENT", "CREATED",
    ]
    assert entries[0]["previous_values"] == {"priority": "MEDIUM"}
    assert entries[0]["new_values"] == {"priority": "HIGH"}
    assert entries[0]["author_name"] == UserRole.ADMIN.value
    assert entries[4]["content"] == "Nota da triagem"
    assert {entry["event_type"] for entry in entries if entry["internal"]} == {
        "ASSIGNED", "DIAGNOSIS_CHANGED", "NOTE",
    }
    times = [datetime.fromisoformat(entry["created_at"]) for entry in entries]
    assert times == sorted(times, reverse=True)

    public = await client.get(history, headers=employee)
    assert public.status_code == 200
    assert public.json() == [entry for entry in entries if not entry["internal"]]
    assert "assignee_id" not in public.text and "diagnosis" not in public.text
    assert (await client.get(history, headers=other_employee)).status_code == 404
    assert (await client.get(history, headers=other_technician)).status_code == 404

    reassigned = await client.patch(
        f"{path}/assignment", headers=admin, json={"technician_id": other_technician_id}
    )
    assert reassigned.status_code == 200
    assert (await client.get(history, headers=technician)).status_code == 404
    updated = await client.get(history, headers=other_technician)
    assert updated.status_code == 200
    assert updated.json()[0]["event_type"] == "REASSIGNED"
    assert updated.json()[1:] == entries


async def test_history_distinguishes_empty_and_inaccessible_tickets(
    client, authorization, accounts, test_db
) -> None:
    with Session(test_db) as session, session.begin():
        category = Category(name="Histórico vazio")
        session.add(category)
        session.flush()
        ticket = Ticket(
            title="Chamado anterior à auditoria",
            description="Descrição",
            category_id=category.id,
            requester_id=accounts[UserRole.EMPLOYEE][0],
            priority=TicketPriority.MEDIUM,
        )
        session.add(ticket)
        session.flush()
        path = f"/tickets/{ticket.public_id}/history"

    employee = authorization[UserRole.EMPLOYEE]
    assert (await client.get(path)).status_code == 401
    response = await client.get(path, headers=employee)
    assert response.status_code == 200 and response.json() == []
    assert (await client.get("/tickets/HD-2147483647/history", headers=employee)).status_code == 404
    assert (await client.get("/tickets/invalid/history", headers=employee)).status_code == 422
