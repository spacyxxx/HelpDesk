from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe

import httpx
import jwt
import pytest

from app.models import UserRole
from app.services.auth import create_access_token

pytestmark = pytest.mark.anyio
PUBLIC_USER_FIELDS = {"id", "name", "email", "role"}


async def test_login_issues_signed_token(client, accounts, password, jwt_secret) -> None:
    user_id, email = accounts[UserRole.EMPLOYEE]
    response = await client.post(
        "/auth/login", json={"email": email.upper(), "password": password}
    )

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert set(body) == {"access_token", "token_type"}
    assert body["token_type"] == "bearer"
    claims = jwt.decode(
        body["access_token"],
        jwt_secret,
        algorithms=["HS256"],
        options={"require": ["sub", "iat", "exp"]},
    )
    assert claims["sub"] == str(user_id)
    assert claims["exp"] - claims["iat"] == 1800


async def test_invalid_credentials_have_same_response(client, accounts, password) -> None:
    _, email = accounts[UserRole.EMPLOYEE]
    wrong = await client.post("/auth/login", json={"email": email, "password": "wrong"})
    unknown = await client.post(
        "/auth/login", json={"email": "unknown@example.com", "password": password}
    )

    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


async def test_invalid_login_does_not_echo_password(client: httpx.AsyncClient) -> None:
    password = token_urlsafe(100)
    response = await client.post(
        "/auth/login", json={"email": "invalid", "password": password}
    )

    assert response.status_code == 422
    assert password not in response.text
    assert all("input" not in item for item in response.json()["detail"])


@pytest.mark.parametrize("jwt_secret", ["", "x" * 31, " " * 32])
async def test_login_and_protected_routes_require_configured_key(
    client, accounts, password, jwt_secret,
) -> None:
    user_id, email = accounts[UserRole.ADMIN]
    token = create_access_token(user_id, token_urlsafe(48))
    login = await client.post("/auth/login", json={"email": email, "password": password})
    me = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    for response in (login, me):
        assert response.status_code == 503
        assert response.json() == {"detail": "Autenticação indisponível."}


@pytest.mark.parametrize("missing", ["sub", "iat", "exp"])
async def test_signed_token_requires_all_session_claims(client, accounts, jwt_secret, missing):
    now = datetime.now(UTC)
    claims = {
        "sub": str(accounts[UserRole.ADMIN][0]), "iat": now, "exp": now + timedelta(minutes=1),
    }
    del claims[missing]
    token = jwt.encode(claims, jwt_secret, algorithm="HS256")
    response = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert token not in response.text


async def test_token_requires_an_existing_account(client, jwt_secret) -> None:
    token = create_access_token(2_147_483_647, jwt_secret)
    response = await client.get("/users", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("case", ["missing", "malformed", "expired", "wrong_signature"])
async def test_rejects_invalid_tokens(client, accounts, jwt_secret, case: str) -> None:
    user_id, _ = accounts[UserRole.ADMIN]
    now = datetime.now(UTC)
    claims = {"sub": str(user_id), "iat": now - timedelta(minutes=2)}
    headers = {}
    if case == "malformed":
        headers["Authorization"] = "Bearer invalid"
    elif case in {"expired", "wrong_signature"}:
        claims["exp"] = now + timedelta(minutes=-1 if case == "expired" else 1)
        key = token_urlsafe(48) if case == "wrong_signature" else jwt_secret
        headers["Authorization"] = f"Bearer {jwt.encode(claims, key, algorithm='HS256')}"

    for path in ("/auth/me", "/users"):
        response = await client.get(path, headers=headers)
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("role", list(UserRole))
async def test_routes_respect_user_role(client, accounts, password, role: UserRole) -> None:
    user_id, email = accounts[role]
    login = await client.post("/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    own_profile = await client.get("/auth/me", headers=headers)
    assert own_profile.status_code == 200
    assert own_profile.headers["cache-control"] == "no-store"
    assert set(own_profile.json()) == PUBLIC_USER_FIELDS
    assert own_profile.json()["id"] == user_id
    assert own_profile.json()["role"] == role.value

    users = await client.get("/users", headers=headers)
    assert users.status_code == (200 if role == UserRole.ADMIN else 403)
    if role == UserRole.ADMIN:
        assert users.headers["cache-control"] == "no-store"
        assert {item["role"] for item in users.json()} == set(UserRole)
        assert all(set(item) == PUBLIC_USER_FIELDS for item in users.json())
