import pytest
from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    Category,
    Ticket,
    TicketComment,
    TicketCommentVisibility,
    TicketPriority,
    User,
    UserRole,
)


@pytest.fixture
def comment_ticket(test_db, accounts):
    with Session(test_db) as session:
        category = Category(name="Categoria de comentários")
        session.add(category)
        session.flush()
        ticket = Ticket(
            title="Chamado para comentários",
            description="Descrição do chamado",
            category_id=category.id,
            requester_id=accounts[UserRole.EMPLOYEE][0],
            priority=TicketPriority.MEDIUM,
        )
        session.add(ticket)
        session.flush()
        yield session, ticket


def test_stores_public_comment_and_internal_note_with_authorship(comment_ticket, accounts):
    session, ticket = comment_ticket
    ticket_id = ticket.id
    technician_id = accounts[UserRole.TECHNICIAN][0]
    session.add_all(
        [
            TicketComment(
                ticket_id=ticket_id,
                author_id=ticket.requester_id,
                content="Ainda preciso de ajuda.",
                visibility=TicketCommentVisibility.PUBLIC,
            ),
            TicketComment(
                ticket_id=ticket_id,
                author_id=technician_id,
                content="Verificar a configuração.",
                visibility=TicketCommentVisibility.INTERNAL,
            ),
        ]
    )
    session.flush()
    session.expire_all()

    rows = session.execute(
        select(TicketComment, User.role)
        .join(User, User.id == TicketComment.author_id)
        .where(TicketComment.ticket_id == ticket_id)
        .order_by(TicketComment.created_at, TicketComment.id)
    ).all()

    assert [(comment.visibility, role) for comment, role in rows] == [
        (TicketCommentVisibility.PUBLIC, UserRole.EMPLOYEE),
        (TicketCommentVisibility.INTERNAL, UserRole.TECHNICIAN),
    ]
    assert rows[0][0].content == "Ainda preciso de ajuda."
    assert rows[1][0].content == "Verificar a configuração."
    assert all(comment.created_at.utcoffset() is not None for comment, _ in rows)


@pytest.mark.parametrize(
    ("changes", "constraint", "column"),
    [
        ({"ticket_id": -1}, "ticket_comments_ticket_id_fkey", None),
        ({"author_id": -1}, "ticket_comments_author_id_fkey", None),
        ({"visibility": "UNKNOWN"}, "ck_ticket_comments_visibility", None),
        ({"visibility": None}, None, "visibility"),
        ({"content": "\t\n "}, "ck_ticket_comments_content", None),
    ],
)
def test_database_rejects_invalid_comment(comment_ticket, changes, constraint, column):
    session, ticket = comment_ticket
    values = {
        "ticket_id": ticket.id,
        "author_id": ticket.requester_id,
        "visibility": TicketCommentVisibility.PUBLIC,
        "content": "Comentário válido.",
    }
    values.update(changes)
    with pytest.raises(IntegrityError) as error:
        session.execute(insert(TicketComment).values(**values))

    assert error.value.orig.diag.constraint_name == constraint
    assert error.value.orig.diag.column_name == column
