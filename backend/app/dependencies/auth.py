from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from sqlalchemy.orm import Session, defer

from ..core.config import Settings, get_settings
from ..models import User, UserRole
from ..services.auth import decode_access_token
from .database import get_db

bearer = HTTPBearer(auto_error=False)


def get_token_secret(settings: Annotated[Settings, Depends(get_settings)]) -> str:
    secret = settings.jwt_secret.get_secret_value()
    if len(secret.strip().encode("utf-8")) < 32:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Autenticação indisponível."
        )
    return secret


def get_current_user(
    response: Response,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    session: Annotated[Session, Depends(get_db)],
    secret: Annotated[str, Depends(get_token_secret)],
) -> User:
    unauthorized = HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "Token ausente ou inválido.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None:
        raise unauthorized
    try:
        user_id = decode_access_token(credentials.credentials, secret)
    except InvalidTokenError:
        raise unauthorized from None

    user = session.get(User, user_id, options=[defer(User.password_hash)])
    if user is None:
        raise unauthorized
    response.headers["Cache-Control"] = "no-store"
    return user


def require_roles(*roles: UserRole) -> Callable[[User], User]:
    def check_role(user: Annotated[User, Depends(get_current_user)]) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Permissão insuficiente.")
        return user

    return check_role
