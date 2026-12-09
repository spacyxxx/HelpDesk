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
        assert set(body) == {"id", "content", "author_id", "author_name", "created_at"}
        assert body["content"] == f"Mensagem {role.value}"
        assert body["author_id"] == accounts[role][0]
        assert body["author_name"] == role.value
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
