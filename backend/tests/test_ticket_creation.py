import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Ticket, TicketEvent, TicketEventType, TicketEventVisibility, UserRole

pytestmark = pytest.mark.anyio


async def test_category_management(client, authorization) -> None:
    admin = authorization[UserRole.ADMIN]
    employee = authorization[UserRole.EMPLOYEE]
    created = await client.post("/categories", headers=admin, json={"name": "  Redes  "})
    assert created.status_code == 201
    category = created.json()
    assert category["name"] == "Redes"
    path = f"/categories/{category['id']}"

    duplicate = await client.post("/categories", headers=admin, json={"name": "REDES"})
    assert duplicate.status_code == 409
    renamed = await client.put(path, headers=admin, json={"name": "Conectividade"})
    assert renamed.status_code == 200
    assert renamed.json() == {"id": category["id"], "name": "Conectividade"}

    listing = await client.get("/categories", headers=employee)
    assert listing.status_code == 200 and renamed.json() in listing.json()
    assert (await client.delete(path, headers=admin)).status_code == 204
    assert (await client.delete(path, headers=admin)).status_code == 404


async def test_employee_opens_ticket_and_preserves_category(
    client, authorization, accounts, test_db
) -> None:
    admin = authorization[UserRole.ADMIN]
    employee = authorization[UserRole.EMPLOYEE]
    category = await client.post("/categories", headers=admin, json={"name": "Aplicativos"})
    assert category.status_code == 201
    category_id = category.json()["id"]
    payload = {"title": "  Erro ao abrir  ", "description": "Tela em branco", "category_id": category_id}
    opened = await client.post("/tickets", headers=employee, json=payload)
    second = await client.post("/tickets", headers=employee, json=payload)
    assert opened.status_code == second.status_code == 201
    body = opened.json()
    assert body["title"] == "Erro ao abrir"
    assert body["status"] == "OPEN"
    assert body["priority"] == "MEDIUM"
    assert body["public_id"] != second.json()["public_id"]
    assert "requester_id" not in body

    with Session(test_db) as session:
        ticket = session.scalar(select(Ticket).where(Ticket.public_id == body["public_id"]))
        assert ticket is not None
        assert ticket.requester_id == accounts[UserRole.EMPLOYEE][0]
        assert ticket.assignee_id is None
        event = session.scalars(select(TicketEvent).where(TicketEvent.ticket_id == ticket.id)).one()
        assert event.event_type == TicketEventType.CREATED
        assert event.visibility == TicketEventVisibility.PUBLIC
        assert event.author_id == ticket.requester_id
        assert event.created_at >= ticket.created_at
        assert event.previous_values is None
        assert event.new_values == {
            "category_id": ticket.category_id, "priority": "MEDIUM", "status": "OPEN"
        }

    assert (await client.delete(f"/categories/{category_id}", headers=admin)).status_code == 409


@pytest.mark.parametrize("role", [UserRole.EMPLOYEE, UserRole.TECHNICIAN])
async def test_category_mutations_require_admin(client, authorization, role) -> None:
    headers = authorization[role]
    payload = {"name": "Categoria"}
    assert (await client.post("/categories", headers=headers, json=payload)).status_code == 403
    assert (await client.put("/categories/1", headers=headers, json=payload)).status_code == 403
    assert (await client.delete("/categories/1", headers=headers)).status_code == 403


async def test_ticket_opening_requires_employee(client, authorization) -> None:
    payload = {"title": "Falha", "description": "Detalhes", "category_id": 1}
    assert (await client.post("/tickets", json=payload)).status_code == 401
    for role in (UserRole.ADMIN, UserRole.TECHNICIAN):
        assert (await client.post("/tickets", headers=authorization[role], json=payload)).status_code == 403


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({}, 404),
        ({"title": "   "}, 422),
        ({"description": "inválido\x00"}, 422),
        ({"category_id": True}, 422),
        ({"requester_id": 99}, 422),
        ({"priority": "CRITICAL"}, 422),
        ({"status": "RESOLVED"}, 422),
    ],
)
async def test_ticket_creation_rejects_invalid_inputs(client, authorization, changes, expected) -> None:
    payload = {"title": "Falha", "description": "Detalhes", "category_id": 2_147_483_647}
    response = await client.post(
        "/tickets", headers=authorization[UserRole.EMPLOYEE], json={**payload, **changes}
    )
    assert response.status_code == expected
