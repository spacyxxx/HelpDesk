from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from ..dependencies.auth import get_current_user, require_roles
from ..dependencies.database import get_db
from ..models import Ticket, User, UserRole
from ..schemas.ticket import (
    StaffTicketDetail,
    TicketAssignment,
    TicketCommentCreate,
    TicketCommentResponse,
    TicketCreate,
    TicketCreated,
    TicketDetail,
    TicketDiagnosis,
    TicketFilters,
    TicketHistoryEntry,
    TicketListItem,
    TicketPriorityChange,
    TicketStatusChange,
)
from ..services.categories import CategoryNotFound
from ..services.tickets import (
    TicketActionError,
    TicketErrorReason,
    assign_ticket,
    change_priority,
    change_status,
    claim_ticket,
    create_internal_note,
    create_public_comment,
    create_ticket,
    get_ticket,
    list_internal_notes,
    list_public_comments,
    list_ticket_history,
    list_tickets,
    record_diagnosis,
)

router = APIRouter(prefix="/tickets", tags=["Chamados"])
PublicId = Annotated[str, Path(pattern=r"^HD-[0-9]{6,10}$")]
DatabaseSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Administrator = Annotated[User, Depends(require_roles(UserRole.ADMIN))]
Technician = Annotated[User, Depends(require_roles(UserRole.TECHNICIAN))]
TicketDetails = StaffTicketDetail | TicketDetail

_ACTION_ERROR_STATUS = {
    TicketErrorReason.NOT_FOUND: status.HTTP_404_NOT_FOUND,
    TicketErrorReason.FORBIDDEN: status.HTTP_403_FORBIDDEN,
    TicketErrorReason.CONFLICT: status.HTTP_409_CONFLICT,
    TicketErrorReason.INVALID_TECHNICIAN: status.HTTP_422_UNPROCESSABLE_CONTENT,
}


async def ticket_action_error(_request: Request, error: TicketActionError) -> JSONResponse:
    return JSONResponse(
        status_code=_ACTION_ERROR_STATUS[error.reason],
        content={"detail": str(error)},
    )


@router.post("", response_model=TicketCreated, status_code=status.HTTP_201_CREATED)
def open_ticket(
    data: TicketCreate,
    user: Annotated[User, Depends(require_roles(UserRole.EMPLOYEE))],
    session: DatabaseSession,
) -> TicketCreated:
    try:
        return create_ticket(session, data, user.id)
    except CategoryNotFound as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from error


@router.get("", response_model=list[TicketListItem])
def read_tickets(
    filters: Annotated[TicketFilters, Query()],
    user: CurrentUser,
    session: DatabaseSession,
) -> list[Ticket]:
    return list_tickets(session, user, filters)


@router.get("/{public_id}")
def read_ticket(public_id: PublicId, user: CurrentUser, session: DatabaseSession) -> TicketDetails:
    detail = get_ticket(session, user, public_id)
    if detail is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chamado não encontrado.")
    return detail


@router.get("/{public_id}/history", response_model_exclude_unset=True)
def read_history(
    public_id: PublicId, user: CurrentUser, session: DatabaseSession
) -> list[TicketHistoryEntry]:
    return list_ticket_history(session, user, public_id)


@router.get("/{public_id}/comments")
def read_comments(
    public_id: PublicId, user: CurrentUser, session: DatabaseSession
) -> list[TicketCommentResponse]:
    return list_public_comments(session, user, public_id)


@router.post("/{public_id}/comments", status_code=status.HTTP_201_CREATED)
def add_comment(
    public_id: PublicId, data: TicketCommentCreate, user: CurrentUser, session: DatabaseSession
) -> TicketCommentResponse:
    return create_public_comment(session, user, public_id, data)


@router.get("/{public_id}/notes")
def read_notes(
    public_id: PublicId, user: CurrentUser, session: DatabaseSession
) -> list[TicketCommentResponse]:
    return list_internal_notes(session, user, public_id)


@router.post("/{public_id}/notes", status_code=status.HTTP_201_CREATED)
def add_note(
    public_id: PublicId, data: TicketCommentCreate, user: CurrentUser, session: DatabaseSession
) -> TicketCommentResponse:
    return create_internal_note(session, user, public_id, data)


@router.patch("/{public_id}/assignment")
def update_assignment(
    public_id: PublicId, data: TicketAssignment, user: Administrator, session: DatabaseSession
) -> TicketDetails:
    return assign_ticket(session, user, public_id, data.technician_id)


@router.post("/{public_id}/claim")
def accept_ticket(
    public_id: PublicId, user: Technician, session: DatabaseSession
) -> TicketDetails:
    return claim_ticket(session, user, public_id)


@router.patch("/{public_id}/priority")
def update_priority(
    public_id: PublicId, data: TicketPriorityChange, user: Administrator,
    session: DatabaseSession,
) -> TicketDetails:
    return change_priority(session, user, public_id, data.priority)


@router.patch("/{public_id}/diagnosis")
def update_diagnosis(
    public_id: PublicId, data: TicketDiagnosis, user: Technician, session: DatabaseSession
) -> TicketDetails:
    return record_diagnosis(session, user, public_id, data.diagnosis)


@router.patch("/{public_id}/status")
def update_status(
    public_id: PublicId, data: TicketStatusChange, user: CurrentUser, session: DatabaseSession
) -> TicketDetails:
    return change_status(session, user, public_id, data)
