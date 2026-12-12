from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.orm import Session

from ..dependencies.auth import get_current_user
from ..dependencies.database import get_db
from ..models import User
from ..schemas.notification import NotificationItem, UnreadCount
from ..services.notifications import count_unread, list_notifications, mark_read

router = APIRouter(prefix="/notifications", tags=["Notificações"])
DatabaseSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


@router.get("")
def history(session: DatabaseSession, user: CurrentUser) -> list[NotificationItem]:
    return list_notifications(session, user)


@router.get("/unread-count")
def unread_count(session: DatabaseSession, user: CurrentUser) -> UnreadCount:
    return UnreadCount(unread=count_unread(session, user))


@router.patch("/read-all", status_code=status.HTTP_204_NO_CONTENT)
def read_all(session: DatabaseSession, user: CurrentUser) -> None:
    mark_read(session, user)


@router.patch("/{notification_id}/read", status_code=status.HTTP_204_NO_CONTENT)
def read_one(
    notification_id: Annotated[int, Path(gt=0, le=2_147_483_647)],
    session: DatabaseSession,
    user: CurrentUser,
) -> None:
    if not mark_read(session, user, notification_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Aviso não encontrado.")
