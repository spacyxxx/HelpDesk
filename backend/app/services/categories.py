from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import Category
from ..schemas.ticket import CategoryResponse, CategoryWrite


class CategoryNotFound(Exception):
    pass


class CategoryConflict(Exception):
    pass


def list_categories(session: Session) -> list[Category]:
    return list(session.scalars(select(Category).order_by(Category.name, Category.id)))


def _get_category(session: Session, category_id: int) -> Category:
    category = session.get(Category, category_id)
    if category is None:
        raise CategoryNotFound("Categoria não encontrada.")
    return category


def save_category(
    session: Session, data: CategoryWrite, category_id: int | None = None
) -> CategoryResponse:
    category = Category() if category_id is None else _get_category(session, category_id)
    category.name = data.name
    session.add(category)
    try:
        session.flush()
        result = CategoryResponse.model_validate(category)
        session.commit()
    except IntegrityError as error:
        session.rollback()
        if error.orig.diag.constraint_name == "uq_categories_name_lower":
            raise CategoryConflict("Já existe uma categoria com esse nome.") from error
        raise
    return result


def delete_category(session: Session, category_id: int) -> None:
    session.delete(_get_category(session, category_id))
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        if error.orig.diag.constraint_name == "tickets_category_id_fkey":
            raise CategoryConflict("A categoria está vinculada a chamados.") from error
        raise
