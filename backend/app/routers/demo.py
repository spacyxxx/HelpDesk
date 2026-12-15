from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..dependencies.auth import get_token_secret
from ..dependencies.database import get_db
from ..models import User, UserRole
from ..schemas.auth import TokenResponse
from ..seed_demo import ACCOUNTS
from ..services.auth import create_access_token

router = APIRouter()


@router.post("/auth/demo/{role}")
def enter_demo(
    role: UserRole,
    response: Response,
    session: Annotated[Session, Depends(get_db)],
    secret: Annotated[str, Depends(get_token_secret)],
) -> TokenResponse:
    email = next(email for profile, _, email in ACCOUNTS if profile == role)
    user_id = session.scalar(select(User.id).where(
        func.current_database() == "helpdesk_demo", User.role == role, User.email == email,
    ))
    if user_id is None:
        raise HTTPException(404, "Perfil de demonstração indisponível.")
    response.headers["Cache-Control"] = "no-store"
    return TokenResponse(access_token=create_access_token(user_id, secret))
