from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.orm import Session

from ..dependencies.auth import require_roles
from ..dependencies.database import get_db
from ..models import User, UserRole
from ..schemas.user import UserCreate, UserProfile, UserResponse
from ..services.users import (
    LastAdministratorError,
    UserEmailConflict,
    UserNotFound,
    create_user,
    list_users,
    update_user,
)

router = APIRouter(
    prefix="/users",
    tags=["Usuários"],
    dependencies=[Depends(require_roles(UserRole.ADMIN))],
)
DatabaseSession = Annotated[Session, Depends(get_db)]
UserId = Annotated[int, Path(gt=0, le=2_147_483_647)]


@router.get("", response_model=list[UserResponse])
def read_users(session: DatabaseSession) -> list[User]:
    return list_users(session)


@router.post("", status_code=status.HTTP_201_CREATED)
def add_user(data: UserCreate, session: DatabaseSession) -> UserResponse:
    try:
        result = UserResponse.model_validate(create_user(session, data))
        session.commit()
    except UserEmailConflict as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    return result


@router.put("/{user_id}")
def edit_user(user_id: UserId, data: UserProfile, session: DatabaseSession) -> UserResponse:
    try:
        result = UserResponse.model_validate(update_user(session, user_id, data))
        session.commit()
    except UserNotFound as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from error
    except (UserEmailConflict, LastAdministratorError) as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    return result
