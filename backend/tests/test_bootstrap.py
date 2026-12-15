import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import manage_users
from app.models import User, UserRole
from app.services.users import password_hasher
from tests.conftest import migrated_test_database


def test_bootstrap_retries_invalid_inputs_and_preserves_admin(monkeypatch, password):
    answers = iter(["Ana", "invalid", "Ana", "ana@example.com"])
    secrets = iter([password, "different", "abc", "abc", password, password])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    monkeypatch.setattr(manage_users, "getpass", lambda _: next(secrets))
    with migrated_test_database() as engine:
        for _ in range(2):
            with Session(engine) as session, session.begin():
                manage_users.bootstrap_admin(session)
        with Session(engine) as session:
            admin = session.scalars(select(User)).one()
            assert admin.role == UserRole.ADMIN
            assert admin.email == "ana@example.com"
            assert password_hasher.verify(admin.password_hash, password)


def test_bootstrap_can_resume_after_interruption(monkeypatch):
    def interrupt(_: str) -> str:
        raise EOFError

    monkeypatch.setattr("builtins.input", interrupt)
    with migrated_test_database() as engine:
        with pytest.raises(EOFError), Session(engine) as session, session.begin():
            manage_users.bootstrap_admin(session)
        with Session(engine) as session:
            assert session.scalar(select(User.id)) is None
