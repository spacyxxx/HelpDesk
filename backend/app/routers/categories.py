from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.orm import Session

from ..dependencies.auth import get_current_user, require_roles
from ..dependencies.database import get_db
from ..models import Category, UserRole
from ..schemas.ticket import CategoryResponse, CategoryWrite
from ..services.categories import (
    CategoryConflict,
    CategoryNotFound,
    delete_category,
    list_categories,
    save_category,
)

router = APIRouter(prefix="/categories", tags=["Categorias"])
AdminOnly = Depends(require_roles(UserRole.ADMIN))
CategoryId = Annotated[int, Path(gt=0, le=2_147_483_647)]
DatabaseSession = Annotated[Session, Depends(get_db)]


@router.get("", response_model=list[CategoryResponse], dependencies=[Depends(get_current_user)])
def read_categories(session: DatabaseSession) -> list[Category]:
    return list_categories(session)


def _save_category(
    session: Session, data: CategoryWrite, category_id: int | None = None
) -> CategoryResponse:
    try:
        return save_category(session, data, category_id)
    except CategoryNotFound as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from error
    except CategoryConflict as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[AdminOnly])
def add_category(data: CategoryWrite, session: DatabaseSession) -> CategoryResponse:
    return _save_category(session, data)


@router.put("/{category_id}", dependencies=[AdminOnly])
def rename_category(
    category_id: CategoryId, data: CategoryWrite, session: DatabaseSession
) -> CategoryResponse:
    return _save_category(session, data, category_id)


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[AdminOnly])
def remove_category(category_id: CategoryId, session: DatabaseSession) -> None:
    try:
        delete_category(session, category_id)
    except CategoryNotFound as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from error
    except CategoryConflict as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
