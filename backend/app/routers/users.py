from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..dependencies.auth import require_roles
from ..dependencies.database import get_db
from ..models import User, UserRole
from ..schemas.user import UserResponse
from ..services.users import list_users

router = APIRouter(
    prefix="/users",
    tags=["Usuários"],
    dependencies=[Depends(require_roles(UserRole.ADMIN))],
)


@router.get("", response_model=list[UserResponse])
def read_users(session: Annotated[Session, Depends(get_db)]) -> list[User]:
    return list_users(session)
