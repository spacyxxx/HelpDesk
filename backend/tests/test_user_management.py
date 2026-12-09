import pytest

from app.models import UserRole

pytestmark = pytest.mark.anyio


async def test_admin_creates_and_edits_user(client, authorization, password):
    admin = authorization[UserRole.ADMIN]
    profile = {
        "name": "Operador da Central",
        "email": "operador@example.com",
        "role": "employee",
    }

    creation = await client.post(
        "/users", headers=admin, json={**profile, "password": password}
    )
    assert creation.status_code == 201
    user_id = creation.json()["id"]
    assert creation.json() == {"id": user_id, **profile}

    duplicate = await client.post(
        "/users",
        headers=admin,
        json={**profile, "email": profile["email"].upper(), "password": password},
    )
    assert duplicate.status_code == 409

    profile.update(email="operador.ti@example.com", role="technician")
    updated = await client.put(f"/users/{user_id}", headers=admin, json=profile)
    assert updated.status_code == 200
    assert updated.json() == {"id": user_id, **profile}
    login = await client.post(
        "/auth/login", json={"email": profile["email"], "password": password}
    )
    assert login.status_code == 200

    profile["email"] = "admin@example.com"
    conflict = await client.put(f"/users/{user_id}", headers=admin, json=profile)
    assert conflict.status_code == 409


@pytest.mark.parametrize("role", [UserRole.EMPLOYEE, UserRole.TECHNICIAN])
async def test_only_admin_can_change_users(client, authorization, accounts, password, role):
    profile = {"name": "Operador", "email": "teste@example.com", "role": "employee"}
    headers = authorization[role]
    created = await client.post(
        "/users", headers=headers, json={**profile, "password": password}
    )
    assert created.status_code == 403
    updated = await client.put(
        f"/users/{accounts[role][0]}", headers=headers, json=profile
    )
    assert updated.status_code == 403
