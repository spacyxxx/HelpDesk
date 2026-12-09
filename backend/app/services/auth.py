from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe

import jwt
from argon2.exceptions import InvalidHashError, VerificationError
from jwt.exceptions import InvalidSubjectError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import User
from ..schemas.auth import LoginRequest
from .users import password_hasher

ACCESS_TOKEN_LIFETIME = timedelta(minutes=30)
JWT_ALGORITHM = "HS256"
_DUMMY_HASH = password_hasher.hash(token_urlsafe(32))


def authenticate(session: Session, credentials: LoginRequest) -> User | None:
    user = session.scalar(
        select(User).where(func.lower(User.email) == func.lower(credentials.email))
    )
    password_hash = user.password_hash if user else _DUMMY_HASH
    try:
        password_hasher.verify(password_hash, credentials.password.get_secret_value())
    except (VerificationError, InvalidHashError):
        return None
    return user


def create_access_token(user_id: int, secret: str) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {"sub": str(user_id), "iat": now, "exp": now + ACCESS_TOKEN_LIFETIME},
        secret,
        algorithm=JWT_ALGORITHM,
    )


def decode_access_token(token: str, secret: str) -> int:
    claims = jwt.decode(
        token,
        secret,
        algorithms=[JWT_ALGORITHM],
        options={"require": ["sub", "iat", "exp"]},
    )
    subject = claims["sub"]
    # User IDs are positive PostgreSQL integers.
    if not subject.isascii() or not subject.isdecimal() or len(subject) > 10:
        raise InvalidSubjectError("Invalid user ID")
    user_id = int(subject)
    if not 0 < user_id <= 2_147_483_647:
        raise InvalidSubjectError("Invalid user ID")
    return user_id
