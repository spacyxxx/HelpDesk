from argon2 import PasswordHasher
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, defer

from ..models import User, UserRole
from ..schemas.user import UserCreate, UserProfile

password_hasher = PasswordHasher()


class UserEmailConflict(ValueError):
    pass


class UserNotFound(ValueError):
    pass


class LastAdministratorError(ValueError):
    pass


def _flush_user(session: Session, user: User) -> User:
    try:
        session.flush()
    except IntegrityError as error:
        if error.orig.diag.constraint_name == "uq_users_email_lower":
            raise UserEmailConflict("Já existe um usuário com esse e-mail.") from error
        raise
    return user


def create_user(session: Session, data: UserCreate) -> User:
    user = User(
        name=data.name,
        email=data.email,
        role=data.role,
        password_hash=password_hasher.hash(data.password.get_secret_value()),
    )
    session.add(user)
    return _flush_user(session, user)


def list_users(session: Session) -> list[User]:
    statement = select(User).options(defer(User.password_hash)).order_by(User.id)
    return list(session.scalars(statement))


def update_user(session: Session, user_id: int, data: UserProfile) -> User:
    user = session.get(User, user_id, options=[defer(User.password_hash)])
    if user is None:
        raise UserNotFound("Usuário não encontrado.")
    if user.role != data.role and data.role != UserRole.ADMIN:
        # Lock the target and admins in ID order. The target may have been promoted
        # since the first read, and simultaneous demotions must leave one admin.
        roles = session.execute(
            select(User.id, User.role)
            .where((User.id == user_id) | (User.role == UserRole.ADMIN))
            .order_by(User.id)
            .with_for_update()
        ).all()
        if roles == [(user_id, UserRole.ADMIN)]:
            raise LastAdministratorError(
                "Esta é a última conta de administrador. Defina outro administrador primeiro."
            )
    user.name = data.name
    user.email = data.email
    user.role = data.role
    return _flush_user(session, user)
