import asyncio
from collections.abc import Iterator

import pytest
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.models import UserRole
from app.schemas.user import UserCreate
from app.services.auth import create_access_token
from app.services.users import create_user
from tests.conftest import migrated_test_database


@pytest.fixture
def test_db() -> Iterator[Engine]:
    # The number of administrators must be independent of accounts created by other tests.
    with migrated_test_database() as engine:
        yield engine


@pytest.mark.anyio
async def test_last_admin_keeps_access_even_on_concurrent_role_changes(
    client, test_db, password, jwt_secret,
) -> None:
    first = {"name": "Primeira conta", "email": "first@example.com", "role": "admin"}
    with Session(test_db) as session, session.begin():
        first_id = create_user(session, UserCreate(**first, password=password)).id

    def headers(user_id: int) -> dict[str, str]:
        return {"Authorization": f"Bearer {create_access_token(user_id, jwt_secret)}"}

    blocked = await client.put(
        f"/users/{first_id}", headers=headers(first_id),
        json={**first, "name": "Outra conta", "role": "employee"},
    )
    assert blocked.status_code == 409
    current = await client.get("/auth/me", headers=headers(first_id))
    assert current.json() == {"id": first_id, **first}

    second = {"name": "Segunda conta", "email": "second@example.com", "role": "admin"}
    created = await client.post(
        "/users", headers=headers(first_id), json={**second, "password": password},
    )
    assert created.status_code == 201
    profiles = {first_id: first, created.json()["id"]: second}
    changes = await asyncio.gather(*(
        client.put(
            f"/users/{user_id}", headers=headers(user_id),
            json={**profile, "role": "technician"},
        )
        for user_id, profile in profiles.items()
    ))
    assert sorted(response.status_code for response in changes) == [200, 409]
    for user_id, change in zip(profiles, changes, strict=True):
        current = await client.get("/auth/me", headers=headers(user_id))
        users = await client.get("/users", headers=headers(user_id))
        if change.status_code == 409:
            assert current.json()["role"] == UserRole.ADMIN
            assert users.status_code == 200
        else:
            assert current.json()["role"] == UserRole.TECHNICIAN
            assert users.status_code == 403
