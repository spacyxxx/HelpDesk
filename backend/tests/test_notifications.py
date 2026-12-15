import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Category, Notification, Ticket, TicketComment, TicketEvent, UserRole
from app.schemas.user import UserCreate
from app.services import tickets
from app.services.auth import create_access_token
from app.services.notification_delivery import notify_pending_sla, record_and_notify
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


async def test_competing_resolutions_publish_only_the_saved_solution(
    client, authorization, public_id,
) -> None:
    technician = authorization[UserRole.TECHNICIAN]
    employee = authorization[UserRole.EMPLOYEE]
    path = f"/tickets/{public_id}"
    assert (await client.post(f"{path}/claim", headers=technician)).status_code == 200

    async def resolve(solution: str):
        return await client.patch(
            f"{path}/status", headers=technician,
            json={"status": "RESOLVED", "solution": solution},
        )

    solutions = ["Fila reiniciada", "Driver atualizado"]
    results = await asyncio.gather(*(resolve(solution) for solution in solutions))
    codes = [response.status_code for response in results]
    assert sorted(codes) == [200, 409]
    winner = codes.index(200)
    saved = results[winner].json()
    assert saved["solution"] == solutions[winner]
    assert saved["resolved_at"] is not None

    detail = await client.get(path, headers=employee)
    assert detail.status_code == 200
    assert detail.json()["status"] == "RESOLVED"
    assert detail.json()["solution"] == saved["solution"]
    assert detail.json()["resolved_at"] == saved["resolved_at"]
    history = await client.get(f"{path}/history", headers=employee)
    assert history.status_code == 200
    resolution, = [row for row in history.json() if row["event_type"] == "RESOLVED"]
    assert resolution["new_values"]["solution"] == saved["solution"]
    assert resolution["new_values"]["resolved_at"] == saved["resolved_at"]
    for recipient in (employee, authorization[UserRole.ADMIN]):
        items = await notices(client, recipient, public_id)
        assert [item["kind"] for item in items].count("RESOLVED") == 1


def _interrupt_after_delivery(
    session: Session, ticket: Ticket, activity: TicketEvent | TicketComment,
) -> None:
    record_and_notify(session, ticket, activity)
    raise RuntimeError("Falha após gravar os avisos")


async def test_failed_resolution_rolls_back_before_retry(
    client, authorization, public_id, monkeypatch,
) -> None:
    technician = authorization[UserRole.TECHNICIAN]
    employee = authorization[UserRole.EMPLOYEE]
    path = f"/tickets/{public_id}"
    assert (await client.post(f"{path}/claim", headers=technician)).status_code == 200
    before = await client.get(path, headers=employee)
    history = await client.get(f"{path}/history", headers=employee)
    assert before.status_code == history.status_code == 200
    inbox = await notices(client, employee, public_id)

    payload = {"status": "RESOLVED", "solution": "Impressora configurada"}
    with monkeypatch.context() as patch:
        patch.setattr(tickets, "record_and_notify", _interrupt_after_delivery)
        with pytest.raises(RuntimeError, match="Falha após gravar os avisos"):
            await client.patch(f"{path}/status", headers=technician, json=payload)

    assert (await client.get(path, headers=employee)).json() == before.json()
    assert (await client.get(f"{path}/history", headers=employee)).json() == history.json()
    assert await notices(client, employee, public_id) == inbox

    retry = await client.patch(f"{path}/status", headers=technician, json=payload)
    assert retry.status_code == 200
    assert retry.json()["solution"] == payload["solution"]
    latest, *previous = await notices(client, employee, public_id)
    assert latest["kind"] == "RESOLVED"
    assert previous == inbox


async def test_private_inbox_and_read_state(client, authorization, public_id):
    admin = authorization[UserRole.ADMIN]
    technician = authorization[UserRole.TECHNICIAN]
    item, = await notices(client, admin, public_id)
    assert item["read_at"] is None
    assert set(item) == {"id", "kind", "created_at", "read_at", "title", "public_id"}
    path = f"/notifications/{item['id']}/read"
    assert (await client.get("/notifications")).status_code == 401
    assert (await client.get("/notifications/unread-count")).status_code == 401
    assert (await client.patch(path)).status_code == 401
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


async def test_retrying_read_ids_preserves_new_activity_and_unread_count(
    client, authorization, public_id,
) -> None:
    admin = authorization[UserRole.ADMIN]
    technician = authorization[UserRole.TECHNICIAN]
    path = f"/tickets/{public_id}"
    assert (await client.post(f"{path}/claim", headers=technician)).status_code == 200
    original = await notices(client, admin, public_id)
    assert len(original) == 3
    count = await client.get("/notifications/unread-count", headers=admin)
    assert count.status_code == 200
    initial = count.json()["unread"]

    # Simulate a repeated request for the original IDs after a partial read.
    paths = [f"/notifications/{item['id']}/read" for item in original]
    assert (await client.patch(paths[0], headers=admin)).status_code == 204
    partial = await notices(client, admin, public_id)
    assert partial[0]["read_at"] is not None
    assert partial[1:] == original[1:]
    comment = await client.post(
        f"{path}/comments", headers=technician, json={"content": "Impressora em teste"}
    )
    assert comment.status_code == 201
    assert (await client.get(path, headers=admin)).status_code == 200
    for read_path in paths:
        assert (await client.patch(read_path, headers=admin)).status_code == 204

    latest, *previous = await notices(client, admin, public_id)
    assert latest["kind"] == "COMMENT" and latest["read_at"] is None
    assert [item["id"] for item in previous] == [item["id"] for item in original]
    assert previous[0] == partial[0]
    assert all(item["read_at"] for item in previous)
    count = await client.get("/notifications/unread-count", headers=admin)
    assert count.json() == {"unread": initial - len(original) + 1}


def _deliveries(session: Session, ticket_id: int) -> list[tuple]:
    rows = session.execute(
        select(Notification.__table__)
        .where(Notification.ticket_id == ticket_id)
        .order_by(Notification.id)
    )
    return [tuple(row) for row in rows]


async def test_replay_preserves_recipients_and_read_state_after_reassignment(
    client, authorization, public_id, test_db, password, jwt_secret,
):
    admin = authorization[UserRole.ADMIN]
    employee = authorization[UserRole.EMPLOYEE]
    technician = authorization[UserRole.TECHNICIAN]
    path = f"/tickets/{public_id}"
    assert (await client.post(f"{path}/claim", headers=technician)).status_code == 200
    # Equal text does not mean the same event. Both public messages must be delivered.
    for _ in range(2):
        result = await client.post(
            f"{path}/comments", headers=employee, json={"content": "Ainda sem acesso"}
        )
        assert result.status_code == 201
    result = await client.post(
        f"{path}/notes", headers=technician, json={"content": "Anotação restrita"}
    )
    assert result.status_code == 201
    items = await notices(client, admin, public_id)
    assert [item["kind"] for item in items] == [
        "COMMENT", "COMMENT", "STATUS_CHANGED", "ASSIGNED", "CREATED",
    ]
    assert [item["kind"] for item in await notices(client, technician, public_id)] == [
        "COMMENT", "COMMENT", "CREATED",
    ]
    assert [item["kind"] for item in await notices(client, employee, public_id)] == [
        "STATUS_CHANGED", "ASSIGNED",
    ]
    assert (await client.patch("/notifications/read-all", headers=admin)).status_code == 204

    with Session(test_db) as session, session.begin():
        new_id = create_user(session, UserCreate(
            name="Técnico recém-cadastrado", email="new-tech@example.com",
            role=UserRole.TECHNICIAN, password=password,
        )).id
    result = await client.patch(
        f"{path}/assignment", headers=admin, json={"technician_id": new_id}
    )
    assert result.status_code == 200

    with Session(test_db) as session, session.begin():
        ticket = session.scalars(select(Ticket).where(Ticket.public_id == public_id)).one()
        ticket_id = ticket.id
        before = _deliveries(session, ticket_id)
        for model in (TicketEvent, TicketComment):
            for activity in session.scalars(select(model).where(model.ticket_id == ticket_id)):
                record_and_notify(session, ticket, activity)
                record_and_notify(session, ticket, activity)

    with Session(test_db) as session:
        assert _deliveries(session, ticket_id) == before
    new_tech = {"Authorization": f"Bearer {create_access_token(new_id, jwt_secret)}"}
    assert [item["kind"] for item in await notices(client, new_tech, public_id)] == [
        "REASSIGNED",
    ]
    assert all(item["read_at"] for item in await notices(client, admin, public_id))


async def test_notification_and_comment_rollback_together(
    client, authorization, public_id, monkeypatch,
):
    monkeypatch.setattr(tickets, "record_and_notify", _interrupt_after_delivery)
    path = f"/tickets/{public_id}/comments"
    admin = authorization[UserRole.ADMIN]
    with pytest.raises(RuntimeError, match="Falha após gravar os avisos"):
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


async def test_role_change_rechecks_alert_access_with_same_token(
    client, authorization, public_id, test_db, password, jwt_secret,
):
    admin = authorization[UserRole.ADMIN]
    profile = {"name": "Suporte", "email": "role-notices@example.com"}
    result = await client.post(
        "/users", headers=admin,
        json={**profile, "role": UserRole.TECHNICIAN, "password": password},
    )
    assert result.status_code == 201
    user_id = result.json()["id"]
    headers = {"Authorization": f"Bearer {create_access_token(user_id, jwt_secret)}"}
    result = await client.patch(
        f"/tickets/{public_id}/assignment", headers=admin, json={"technician_id": user_id}
    )
    assert result.status_code == 200
    with Session(test_db) as session, session.begin():
        deadline = session.scalar(
            select(Ticket.first_response_due_at).where(Ticket.public_id == public_id)
        )
        notify_pending_sla(session, deadline)

    async def change_role(role: UserRole) -> None:
        result = await client.put(
            f"/users/{user_id}", headers=admin, json={**profile, "role": role}
        )
        assert result.status_code == 200

    async def unread() -> int:
        result = await client.get("/notifications/unread-count", headers=headers)
        assert result.status_code == 200
        return result.json()["unread"]

    alert, assignment = await notices(client, headers, public_id)
    assert alert["kind"] == "RESPONSE_AT_RISK"
    assert await unread() == 2
    read_alert = f"/notifications/{alert['id']}/read"
    await change_role(UserRole.EMPLOYEE)
    assert await unread() == 1
    history = await client.get("/notifications", headers=headers)
    assert history.json() == [{**assignment, "title": None, "public_id": None}]
    assert (await client.patch(read_alert, headers=headers)).status_code == 404
    assert (await client.patch("/notifications/read-all", headers=headers)).status_code == 204
    assert await unread() == 0

    # Bulk read must have skipped the hidden alert.
    await change_role(UserRole.TECHNICIAN)
    assert await unread() == 1
    assert (await notices(client, headers, public_id))[0] == alert
    assert (await client.patch(read_alert, headers=headers)).status_code == 204
    read = await notices(client, headers, public_id)
    with Session(test_db) as session, session.begin():
        notify_pending_sla(session, deadline)
    assert await notices(client, headers, public_id) == read
    assert await unread() == 0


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
