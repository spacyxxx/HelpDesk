import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import seed_demo
from app.models import (
    Category, Notification, NotificationKind, Ticket, TicketComment, TicketStatus, User, UserRole,
)
from app.services.users import password_hasher
from tests.conftest import migrated_test_database


def test_demo_is_guarded_atomic_and_single_use(monkeypatch: pytest.MonkeyPatch) -> None:
    with migrated_test_database() as engine:
        with pytest.raises(seed_demo.DemoUnavailable, match="não autorizado"):
            with Session(engine) as outer, outer.begin():
                seed_demo.seed_demo(outer)

        # Keep the randomly named test database isolated from any real demo.
        monkeypatch.setattr(seed_demo, "_require_demo_database", lambda outer: None)

        def interrupt(session: Session) -> None:
            raise RuntimeError("interrupted")

        with monkeypatch.context() as failure:
            failure.setattr(seed_demo, "notify_pending_sla", interrupt)
            with pytest.raises(RuntimeError, match="interrupted"):
                with Session(engine) as outer, outer.begin():
                    seed_demo.seed_demo(outer)

        with Session(engine) as outer, outer.begin():
            for model in (User, Category, Ticket, Notification):
                assert outer.scalar(select(func.count()).select_from(model)) == 0
            passwords = seed_demo.seed_demo(outer)

        with pytest.raises(seed_demo.DemoUnavailable, match="já contém"):
            with Session(engine) as outer, outer.begin():
                seed_demo.seed_demo(outer)

        with Session(engine) as session:
            assert len(set(passwords.values())) == 3
            users = session.scalars(select(User)).all()
            assert len(users) == 21
            assert sum(user.role == UserRole.TECHNICIAN for user in users) == 5
            assert sum(user.role == UserRole.EMPLOYEE for user in users) == 15
            for user in users:
                if user.email in passwords:
                    assert password_hasher.verify(user.password_hash, passwords[user.email])
            statuses = session.scalars(select(Ticket.status)).all()
            assert len(statuses) == 50
            assert session.scalar(select(func.count()).select_from(Category)) == 8
            assert session.scalar(select(func.count()).select_from(TicketComment)) >= 120
            assert session.scalar(select(func.count(func.distinct(func.date(Ticket.created_at))))) >= 25
            assert set(session.scalars(select(Notification.read_at.is_(None)))) == {True, False}
            assert set(statuses) == set(TicketStatus)
            kinds = set(session.scalars(select(Notification.kind)))
            assert NotificationKind.RESPONSE_BREACHED in kinds
            assert NotificationKind.RESPONSE_AT_RISK in kinds


@pytest.mark.anyio
async def test_normal_installation_has_no_quick_login(client) -> None:
    assert (await client.post("/auth/demo/admin")).status_code == 404
    assert '<html lang="pt-BR" data-demo>' not in (await client.get("/")).text
