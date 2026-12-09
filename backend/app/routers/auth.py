from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from ..dependencies.auth import get_current_user, get_token_secret
from ..dependencies.database import get_db
from ..models import User
from ..schemas.auth import LoginRequest, TokenResponse
from ..schemas.user import UserResponse
from ..services.auth import authenticate, create_access_token

router = APIRouter(prefix="/auth", tags=["Autenticação"])


@router.post("/login", response_model=TokenResponse)
def login(
    credentials: LoginRequest,
    response: Response,
    session: Annotated[Session, Depends(get_db)],
    secret: Annotated[str, Depends(get_token_secret)],
) -> TokenResponse:
    user = authenticate(session, credentials)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail ou senha inválidos.")

    response.headers["Cache-Control"] = "no-store"
    return TokenResponse(access_token=create_access_token(user.id, secret))


@router.get("/me", response_model=UserResponse)
def read_current_user(user: Annotated[User, Depends(get_current_user)]) -> User:
    return user
