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
