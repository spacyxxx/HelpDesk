from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Category, Ticket, UserRole
from app.schemas.user import UserCreate
from app.services import tickets
from app.services.notification_delivery import notify_pending_sla
from app.services.users import create_user

pytestmark = pytest.mark.anyio


@pytest.fixture(scope="module")
def category_id(test_db):
    with Session(test_db) as session, session.begin():
        category = Category(name="Notificações")
        session.add(category)
        session.flush()
        return category.id


@pytest.fixture
async def public_id(client, authorization, category_id):
    result = await client.post(
        "/tickets", headers=authorization[UserRole.EMPLOYEE],
        json={
            "title": "Falha na impressora", "description": "Sem papel na bandeja",
            "category_id": category_id,
        },
    )
    assert result.status_code == 201
    return result.json()["public_id"]


async def notices(client, headers, public_id):
    result = await client.get("/notifications", headers=headers)
    assert result.status_code == 200
    return [item for item in result.json() if item["public_id"] == public_id]


async def test_ticket_activity(client, authorization, public_id, accounts):
    admin = authorization[UserRole.ADMIN]
    employee = authorization[UserRole.EMPLOYEE]
    technician = authorization[UserRole.TECHNICIAN]
    ticket = f"/tickets/{public_id}"

    async def kinds(headers):
        return [item["kind"] for item in await notices(client, headers, public_id)]

    assert await kinds(employee) == []
    assert await kinds(technician) == await kinds(admin) == ["CREATED"]
    response = await client.patch(
        f"{ticket}/assignment", headers=admin,
        json={"technician_id": accounts[UserRole.TECHNICIAN][0]},
    )
    assert response.status_code == 200
    assert await kinds(employee) == ["ASSIGNED"]
    assert await kinds(technician) == ["ASSIGNED", "CREATED"]
    for path in ("notes", "comments"):
        response = await client.post(
            f"{ticket}/{path}", headers=technician, json={"content": "Texto do atendimento"}
        )
        assert response.status_code == 201
    for change in [{"status": "IN_PROGRESS"}, {"status": "RESOLVED", "solution": "Corrigido"}]:
        response = await client.patch(f"{ticket}/status", headers=technician, json=change)
        assert response.status_code == 200
    assert await kinds(employee) == ["RESOLVED", "STATUS_CHANGED", "COMMENT", "ASSIGNED"]
    assert await kinds(admin) == ["RESOLVED", "STATUS_CHANGED", "COMMENT", "CREATED"]
    assert await kinds(technician) == ["ASSIGNED", "CREATED"]
    response = await client.patch(
        f"{ticket}/status", headers=employee, json={"status": "IN_PROGRESS"}
    )
    assert response.status_code == 200
    assert (await kinds(technician))[0] == "REOPENED"


async def test_private_inbox_and_read_state(client, authorization, public_id):
    admin = authorization[UserRole.ADMIN]
    technician = authorization[UserRole.TECHNICIAN]
    item, = await notices(client, admin, public_id)
    assert item["read_at"] is None
    assert set(item) == {"id", "kind", "created_at", "read_at", "title", "public_id"}
    path = f"/notifications/{item['id']}/read"
    assert (await client.get("/notifications")).status_code == 401
    assert (await client.patch("/notifications/read-all")).status_code == 401
    assert (await client.patch("/notifications/0/read", headers=admin)).status_code == 422
    assert (await client.patch(path, headers=technician)).status_code == 404
    assert (await notices(client, admin, public_id))[0]["read_at"] is None
    assert (await client.patch(path, headers=admin)).status_code == 204
    read_at = (await notices(client, admin, public_id))[0]["read_at"]
    assert read_at is not None
    assert (await client.patch(path, headers=admin)).status_code == 204
    assert (await notices(client, admin, public_id))[0]["read_at"] == read_at
    assert (await client.patch("/notifications/read-all", headers=admin)).status_code == 204
    count = await client.get("/notifications/unread-count", headers=admin)
    assert count.json() == {"unread": 0}
    assert (await notices(client, technician, public_id))[0]["read_at"] is None


async def test_notification_and_comment_rollback_together(
    client, authorization, public_id, monkeypatch,
):
    deliver = tickets.notify_activity

    def interrupt(session, ticket, activity):
        deliver(session, ticket, activity)
        raise RuntimeError("Falha antes do commit")

    monkeypatch.setattr(tickets, "notify_activity", interrupt)
    path = f"/tickets/{public_id}/comments"
    admin = authorization[UserRole.ADMIN]
    with pytest.raises(RuntimeError, match="Falha antes do commit"):
        await client.post(
            path, headers=authorization[UserRole.EMPLOYEE], json={"content": "Reverter"}
        )
    assert (await client.get(path, headers=admin)).json() == []
    assert [item["kind"] for item in await notices(client, admin, public_id)] == ["CREATED"]


async def test_old_notice_hides_inaccessible_ticket(
    client, authorization, public_id, test_db, password, accounts,
):
    admin = authorization[UserRole.ADMIN]
    technician = authorization[UserRole.TECHNICIAN]
    with Session(test_db) as session, session.begin():
        other = create_user(session, UserCreate(
            name="Outro técnico", email="notice-tech@example.com",
            role=UserRole.TECHNICIAN, password=password,
        ))
        other_id = other.id
    async def assign(assignee):
        response = await client.patch(
            f"/tickets/{public_id}/assignment", headers=admin, json={"technician_id": assignee}
        )
        assert response.status_code == 200

    await assign(accounts[UserRole.TECHNICIAN][0])
    with Session(test_db) as session, session.begin():
        deadline = session.scalar(
            select(Ticket.first_response_due_at).where(Ticket.public_id == public_id)
        )
        notify_pending_sla(session, deadline)
    alert, assigned, created = await notices(client, technician, public_id)
    assert alert["kind"] == "RESPONSE_AT_RISK"
    await assign(other_id)
    response = await client.get("/notifications", headers=technician)
    assert alert["id"] not in {row["id"] for row in response.json()}
    path = f"/notifications/{alert['id']}/read"
    assert (await client.patch(path, headers=technician)).status_code == 404
    prior = [row for row in response.json() if row["id"] in {assigned["id"], created["id"]}]
    assert len(prior) == 2
    assert all(row["public_id"] is None and row["title"] is None for row in prior)
    employee = authorization[UserRole.EMPLOYEE]
    assert (await notices(client, employee, public_id))[0]["kind"] == "REASSIGNED"


async def test_pending_sla_alerts(client, authorization, public_id, test_db, accounts):
    admin = authorization[UserRole.ADMIN]
    technician = authorization[UserRole.TECHNICIAN]
    employee = authorization[UserRole.EMPLOYEE]
    response = await client.patch(
        f"/tickets/{public_id}/assignment", headers=admin,
        json={"technician_id": accounts[UserRole.TECHNICIAN][0]},
    )
    assert response.status_code == 200
    with Session(test_db) as session, session.begin():
        ticket = session.scalar(select(Ticket).where(Ticket.public_id == public_id))
        for at in (ticket.first_response_due_at, ticket.resolution_due_at + timedelta(seconds=1)):
            notify_pending_sla(session, at)
            notify_pending_sla(session, at)
    for headers, events in ((admin, ["CREATED"]), (technician, ["ASSIGNED", "CREATED"])):
        items = await notices(client, headers, public_id)
        assert sorted(item["kind"] for item in items) == events + [
            "RESOLUTION_BREACHED", "RESPONSE_AT_RISK", "RESPONSE_BREACHED",
        ]
    assert [i["kind"] for i in await notices(client, employee, public_id)] == ["ASSIGNED"]
