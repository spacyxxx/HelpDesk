from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Category,
    Ticket,
    TicketComment,
    TicketCommentVisibility,
    TicketPriority,
    TicketStatus,
    UserRole,
)
from app.schemas.user import UserCreate
from app.services.auth import create_access_token
from app.services.users import create_user

pytestmark = pytest.mark.anyio


@pytest.fixture(scope="module")
def comment_targets(test_db, accounts, password):
    with Session(test_db) as session, session.begin():
        category = Category(name="Comentários via API")
        session.add(category)
        session.flush()
        base = {
            "description": "Descrição do chamado",
            "category_id": category.id,
            "requester_id": accounts[UserRole.EMPLOYEE][0],
            "priority": TicketPriority.MEDIUM,
        }
        technician_id = accounts[UserRole.TECHNICIAN][0]
        assigned = Ticket(
            **base, title="Em atendimento", assignee_id=technician_id,
            status=TicketStatus.IN_PROGRESS,
        )
        available = Ticket(**base, title="Na fila de atendimento")
        closed = Ticket(
            **base, title="Atendimento fechado", assignee_id=technician_id,
            status=TicketStatus.CLOSED, solution="Solução aplicada", resolved_at=datetime.now(UTC),
        )
        session.add_all([assigned, available, closed])
        session.flush()
        session.add_all(
            [
                TicketComment(
                    ticket_id=assigned.id, author_id=technician_id,
                    visibility=TicketCommentVisibility.INTERNAL, content="Nota reservada.",
                ),
                TicketComment(
                    ticket_id=closed.id, author_id=technician_id,
                    visibility=TicketCommentVisibility.PUBLIC, content="Comentário anterior.",
                ),
                TicketComment(
                    ticket_id=closed.id, author_id=technician_id,
                    visibility=TicketCommentVisibility.INTERNAL, content="Nota anterior.",
                ),
            ]
        )
        outsiders = [
            create_user(
                session,
                UserCreate(
                    name=f"Outra conta {role.value}",
                    email=f"comments-{role.value}@example.com",
                    role=role,
                    password=password,
                ),
            ).id
            for role in (UserRole.EMPLOYEE, UserRole.TECHNICIAN)
        ]
        return assigned.public_id, available.public_id, closed.public_id, outsiders


async def test_public_comments_persist_and_hide_internal_notes(
    client, authorization, accounts, test_db, comment_targets
) -> None:
    assigned, _, _, _ = comment_targets
    path = f"/tickets/{assigned}/comments"
    expected = []
    for role in UserRole:
        response = await client.post(
            path, headers=authorization[role], json={"content": f"  Mensagem {role.value}  "}
        )
        assert response.status_code == 201
        body = response.json()
        assert set(body) == {
            "id", "content", "author_id", "author_name", "author_role", "created_at"
        }
        assert body["content"] == f"Mensagem {role.value}"
        assert body["author_id"] == accounts[role][0]
        assert body["author_name"] == role.value
        assert body["author_role"] == role.value
        assert datetime.fromisoformat(body["created_at"]).utcoffset() is not None
        expected.append(body)

    for role in UserRole:
        listed = await client.get(path, headers=authorization[role])
        assert listed.status_code == 200
        assert listed.json() == expected

    with Session(test_db) as session:
        comments = session.scalars(
            select(TicketComment).where(TicketComment.id.in_([item["id"] for item in expected]))
        ).all()
        assert {comment.author_id for comment in comments} == {
            accounts[role][0] for role in UserRole
        }
        assert all(comment.visibility == TicketCommentVisibility.PUBLIC for comment in comments)


async def test_technician_can_comment_on_available_ticket(
    client, authorization, comment_targets
) -> None:
    _, available, _, _ = comment_targets
    path = f"/tickets/{available}/comments"
    technician = authorization[UserRole.TECHNICIAN]
    before = await client.get(path, headers=technician)
    assert before.status_code == 200
    assert before.json() == []
    posted = await client.post(path, headers=technician, json={"content": "Vou verificar."})
    assert posted.status_code == 201


async def test_comments_respect_ticket_access(client, jwt_secret, comment_targets) -> None:
    assigned, _, _, outsiders = comment_targets
    path = f"/tickets/{assigned}/comments"
    payload = {"content": "Mensagem"}
    assert (await client.get(path)).status_code == 401
    assert (await client.post(path, json=payload)).status_code == 401
    for user_id in outsiders:
        headers = {"Authorization": f"Bearer {create_access_token(user_id, jwt_secret)}"}
        hidden = await client.get(path, headers=headers)
        unknown = await client.get("/tickets/HD-9999999999/comments", headers=headers)
        forbidden_write = await client.post(path, headers=headers, json=payload)
        unknown_write = await client.post(
            "/tickets/HD-9999999999/comments", headers=headers, json=payload
        )
        assert hidden.status_code == unknown.status_code == 404
        assert hidden.json() == unknown.json()
        assert forbidden_write.status_code == unknown_write.status_code == 404
        assert forbidden_write.json() == unknown_write.json()


async def test_closed_ticket_only_allows_reading_comments(
    client, authorization, comment_targets
) -> None:
    _, _, closed, _ = comment_targets
    path = f"/tickets/{closed}/comments"
    admin = authorization[UserRole.ADMIN]
    posted = await client.post(path, headers=admin, json={"content": "Novo comentário"})
    assert posted.status_code == 409
    listed = await client.get(path, headers=admin)
    assert listed.status_code == 200
    assert [comment["content"] for comment in listed.json()] == ["Comentário anterior."]


@pytest.mark.parametrize(
    "payload",
    [
        {"content": " \t\n "},
        {"content": "texto\x00"},
        {"content": "a" * 10_001},
        {"content": "Mensagem", "visibility": "INTERNAL"},
        {"content": "Mensagem", "author_id": 1},
    ],
)
async def test_rejects_invalid_comment_input(
    client, authorization, comment_targets, payload
) -> None:
    assigned, _, _, _ = comment_targets
    response = await client.post(
        f"/tickets/{assigned}/comments",
        headers=authorization[UserRole.EMPLOYEE],
        json=payload,
    )
    assert response.status_code == 422


async def test_authorized_staff_can_publish_and_read_notes(
    client, authorization, accounts, test_db, comment_targets
) -> None:
    assigned, _, _, _ = comment_targets
    path = f"/tickets/{assigned}/notes"
    notes = []
    for role in (UserRole.TECHNICIAN, UserRole.ADMIN):
        posted = await client.post(
            path, headers=authorization[role], json={"content": f"Nota de {role.value}"}
        )
        assert posted.status_code == 201
        assert posted.json()["author_id"] == accounts[role][0]
        assert posted.json()["author_role"] == role.value
        notes.append(posted.json())

    ids = {note["id"] for note in notes}
    for role in (UserRole.TECHNICIAN, UserRole.ADMIN):
        listing = await client.get(path, headers=authorization[role])
        assert listing.status_code == 200
        assert [item for item in listing.json() if item["id"] in ids] == notes

    for role in UserRole:
        public = await client.get(f"/tickets/{assigned}/comments", headers=authorization[role])
        assert public.status_code == 200
        assert ids.isdisjoint(item["id"] for item in public.json())

    with Session(test_db) as session:
        persisted = session.scalars(
            select(TicketComment).where(TicketComment.id.in_(ids))
        ).all()
        assert {item.id for item in persisted} == ids
        assert all(item.visibility == TicketCommentVisibility.INTERNAL for item in persisted)


async def test_notes_check_authentication_and_ticket_assignment(
    client, authorization, jwt_secret, comment_targets
) -> None:
    assigned, available, _, outsiders = comment_targets
    assigned_path = f"/tickets/{assigned}/notes"
    payload = {"content": "Nota que não deve ser publicada"}
    assert (await client.get(assigned_path)).status_code == 401
    assert (await client.post(assigned_path, json=payload)).status_code == 401
    for path, headers, expected in (
        (assigned_path, authorization[UserRole.EMPLOYEE], 403),
        (f"/tickets/{available}/notes", authorization[UserRole.TECHNICIAN], 403),
        (
            assigned_path,
            {"Authorization": f"Bearer {create_access_token(outsiders[1], jwt_secret)}"},
            404,
        ),
    ):
        listed = await client.get(path, headers=headers)
        posted = await client.post(path, headers=headers, json=payload)
        assert listed.status_code == posted.status_code == expected
        assert "Nota reservada." not in listed.text


async def test_closed_ticket_allows_staff_to_read_previous_notes(
    client, authorization, comment_targets
) -> None:
    _, _, closed, _ = comment_targets
    path = f"/tickets/{closed}/notes"
    technician = authorization[UserRole.TECHNICIAN]
    posted = await client.post(path, headers=technician, json={"content": "Outra nota"})
    assert posted.status_code == 409
    listed = await client.get(path, headers=technician)
    assert listed.status_code == 200
    assert [item["content"] for item in listed.json()] == ["Nota anterior."]
