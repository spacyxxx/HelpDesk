from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session

from app.models import Category, Ticket, TicketPriority, TicketStatus, UserRole
from app.schemas.user import UserCreate
from app.services.users import create_user

pytestmark = pytest.mark.anyio


@pytest.fixture(scope="module")
def ticket_data(test_db, accounts, password):
    with Session(test_db) as session, session.begin():
        other_employee = create_user(
            session,
            UserCreate(
                name="Outra pessoa", email="other-employee@example.com",
                role=UserRole.EMPLOYEE, password=password,
            ),
        )
        other_technician = create_user(
            session,
            UserCreate(
                name="Outro técnico", email="other-technician@example.com",
                role=UserRole.TECHNICIAN, password=password,
            ),
        )
        category = Category(name="Leitura de chamados")
        session.add(category)
        session.flush()
        employee_id = accounts[UserRole.EMPLOYEE][0]
        technician_id = accounts[UserRole.TECHNICIAN][0]
        options = {
            "description": "Descrição detalhada",
            "category_id": category.id,
            "priority": TicketPriority.MEDIUM,
        }
        data = {
            "available": Ticket(
                **options, title="Impressora 100% lenta", requester_id=employee_id
            ),
            "assigned": Ticket(
                **options, title="Impressora travada", requester_id=other_employee.id,
                assignee_id=technician_id, status=TicketStatus.IN_PROGRESS,
                diagnosis="Diagnóstico do atendimento",
            ),
            "other": Ticket(
                **options, title="Chamado de outro técnico", requester_id=other_employee.id,
                assignee_id=other_technician.id,
            ),
            "resolved": Ticket(
                **options, title="Chamado resolvido", requester_id=employee_id,
                status=TicketStatus.RESOLVED, diagnosis="Diagnóstico interno",
                solution="Solução confirmada", resolved_at=datetime.now(UTC),
            ),
        }
        session.add_all(data.values())
        session.flush()
        return category.id, {name: ticket.public_id for name, ticket in data.items()}


@pytest.mark.parametrize(
    ("role", "visible"),
    [
        (UserRole.EMPLOYEE, ["resolved", "available"]),
        (UserRole.TECHNICIAN, ["assigned", "available"]),
        (UserRole.ADMIN, ["resolved", "other", "assigned", "available"]),
    ],
)
async def test_list_and_detail_use_same_visibility(
    client, authorization, ticket_data, role, visible
) -> None:
    category_id, codes = ticket_data
    headers = authorization[role]
    response = await client.get("/tickets", headers=headers, params={"category_id": category_id})
    assert response.status_code == 200
    assert [ticket["public_id"] for ticket in response.json()] == [codes[name] for name in visible]
    assert all("description" not in ticket and "diagnosis" not in ticket for ticket in response.json())

    for name, code in codes.items():
        detail = await client.get(f"/tickets/{code}", headers=headers)
        assert detail.status_code == (200 if name in visible else 404)
        if detail.status_code == 200:
            body = detail.json()
            assert body["description"] == "Descrição detalhada"
            assert ("sla" in body) == (role in (UserRole.ADMIN, UserRole.TECHNICIAN))
            assert ("diagnosis" in body) == (
                role == UserRole.ADMIN or (role == UserRole.TECHNICIAN and name == "assigned")
            )
            if name == "resolved":
                assert body["solution"] == "Solução confirmada"


async def test_ticket_filters_search_and_pagination(client, authorization, ticket_data) -> None:
    category_id, codes = ticket_data
    headers = authorization[UserRole.TECHNICIAN]
    cases = [
        ({"queue": "available"}, [codes["available"]]),
        ({"queue": "mine"}, [codes["assigned"]]),
        ({"status": "OPEN", "priority": "MEDIUM", "q": "impressora"}, [codes["available"]]),
        ({"priority": "LOW"}, []),
        ({"q": codes["assigned"].lower()}, [codes["assigned"]]),
        ({"q": "%"}, [codes["available"]]),
        ({"q": codes["other"]}, []),
        ({"limit": 1, "offset": 1}, [codes["available"]]),
    ]
    for filters, expected in cases:
        response = await client.get(
            "/tickets", headers=headers, params={"category_id": category_id, **filters}
        )
        assert response.status_code == 200
        assert [ticket["public_id"] for ticket in response.json()] == expected


async def test_ticket_reads_reject_unauthorized_and_invalid_requests(client, authorization) -> None:
    assert (await client.get("/tickets")).status_code == 401
    assert (await client.get("/tickets/HD-000001")).status_code == 401
    headers = authorization[UserRole.EMPLOYEE]
    assert (await client.get("/tickets", params={"limit": 101}, headers=headers)).status_code == 422
    assert (await client.get("/tickets", params={"q": "\x00"}, headers=headers)).status_code == 422
    assert (await client.get("/tickets/HD-2147483647", headers=headers)).status_code == 404


async def test_role_change_revokes_private_ticket_data_in_existing_session(
    client, authorization, password,
) -> None:
    admin = authorization[UserRole.ADMIN]
    profile = {"name": "Solicitante", "email": "requester-role@example.com", "role": "employee"}
    created = await client.post("/users", headers=admin, json={**profile, "password": password})
    assert created.status_code == 201
    account = f"/users/{created.json()['id']}"
    login = await client.post(
        "/auth/login", json={"email": profile["email"], "password": password}
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    category = await client.post("/categories", headers=admin, json={"name": "Troca de perfil"})
    assert category.status_code == 201
    opened = await client.post(
        "/tickets", headers=headers,
        json={"title": "Rede", "description": "Sem conexão", "category_id": category.json()["id"]},
    )
    assert opened.status_code == 201
    path = f"/tickets/{opened.json()['public_id']}"
    note = await client.post(f"{path}/notes", headers=admin, json={"content": "Nota restrita"})
    assert note.status_code == 201

    promoted = await client.put(account, headers=admin, json={**profile, "role": "admin"})
    assert promoted.status_code == 200
    staff = await client.get(path, headers=headers)
    assert staff.status_code == 200 and "sla" in staff.json()
    history = await client.get(f"{path}/history", headers=headers)
    assert history.json()[0]["content"] == "Nota restrita"

    restored = await client.put(account, headers=admin, json=profile)
    assert restored.status_code == 200
    detail = await client.get(path, headers=headers)
    assert detail.status_code == 200
    assert {"sla", "assignee_id", "diagnosis"}.isdisjoint(detail.json())
    assert (await client.get(f"{path}/notes", headers=headers)).status_code == 403
    history = await client.get(f"{path}/history", headers=headers)
    assert [item["event_type"] for item in history.json()] == ["CREATED"]
    overview = await client.get("/dashboard/overview", headers=headers)
    assert [item["event_type"] for item in overview.json()["recent_activity"]] == ["CREATED"]
