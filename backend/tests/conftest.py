import os
import subprocess
import sys
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from pathlib import Path
from secrets import token_urlsafe
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.dependencies.database import get_db
from app.main import app
from app.models import UserRole
from app.schemas.user import UserCreate
from app.services.auth import create_access_token
from app.services.users import create_user

ROOT = Path(__file__).resolve().parents[2]


def upgrade_test_database(engine: Engine, revision: str = "head") -> None:
    database = engine.url.database
    if not database or not database.startswith("helpdesk_test_"):
        raise ValueError("A migração de teste exige um banco temporário.")
    subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", revision],
        cwd=ROOT,
        env={**os.environ, "POSTGRES_DB": database},
        check=True,
    )


@contextmanager
def migrated_test_database(revision: str = "head") -> Iterator[Engine]:
    url = Settings().database_url
    name = f"helpdesk_test_{uuid4().hex}"
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as connection:
            connection.exec_driver_sql(f'CREATE DATABASE "{name}"')
        engine = create_engine(url.set(database=name))
        try:
            upgrade_test_database(engine, revision)
            yield engine
        finally:
            engine.dispose()
            with admin.connect() as connection:
                connection.exec_driver_sql(f'DROP DATABASE "{name}"')
    finally:
        admin.dispose()


@pytest.fixture(scope="session")
def test_db() -> Iterator[Engine]:
    with migrated_test_database() as engine:
        yield engine


@pytest.fixture(scope="session")
def password() -> str:
    return token_urlsafe(18)


@pytest.fixture(scope="session")
def accounts(test_db: Engine, password: str) -> dict[UserRole, tuple[int, str]]:
    accounts = {}
    with Session(test_db) as session, session.begin():
        for role in UserRole:
            email = f"{role.value}@example.com"
            user = create_user(
                session,
                UserCreate(name=role.value, email=email, role=role, password=password),
            )
            accounts[role] = (user.id, email)
    return accounts


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def jwt_secret() -> str:
    return token_urlsafe(48)


@pytest.fixture
def authorization(accounts, jwt_secret: str) -> dict[UserRole, dict[str, str]]:
    return {
        role: {"Authorization": f"Bearer {create_access_token(user_id, jwt_secret)}"}
        for role, (user_id, _) in accounts.items()
    }


@pytest.fixture
async def client(
    test_db: Engine, jwt_secret: str, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[httpx.AsyncClient]:
    def test_session() -> Iterator[Session]:
        with Session(test_db) as session:
            yield session

    settings = Settings(jwt_secret=jwt_secret)
    monkeypatch.setitem(app.dependency_overrides, get_db, test_session)
    monkeypatch.setitem(app.dependency_overrides, get_settings, lambda: settings)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as test_client:
        yield test_client
