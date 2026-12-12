from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from ..models import TicketEventType, TicketPriority, TicketStatus, UserRole


class CategoryWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, StringConstraints(strip_whitespace=True)] = Field(
        min_length=1, max_length=100, pattern=r"^[^\x00]+$"
    )


class CategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class TicketCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Annotated[str, StringConstraints(strip_whitespace=True)] = Field(
        min_length=1, max_length=200, pattern=r"^[^\x00]+$"
    )
    description: Annotated[str, StringConstraints(strip_whitespace=True)] = Field(
        min_length=1, max_length=10_000, pattern=r"^[^\x00]+$"
    )
    category_id: int = Field(strict=True, gt=0, le=2_147_483_647)


class TicketSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    public_id: str
    title: str
    category_id: int
    priority: TicketPriority
    status: TicketStatus
    created_at: datetime


class TicketCreated(TicketSummary):
    description: str


class TicketListItem(TicketSummary):
    updated_at: datetime


class SlaState(StrEnum):
    ON_TIME = "ON_TIME"
    AT_RISK = "AT_RISK"
    BREACHED = "BREACHED"


class SlaMilestone(BaseModel):
    due_at: datetime
    state: SlaState


class TicketSla(BaseModel):
    state: SlaState
    first_response: SlaMilestone
    resolution: SlaMilestone


class TicketDetail(TicketListItem):
    description: str
    first_response_at: datetime | None
    resolved_at: datetime | None
    solution: str | None
    sla: TicketSla | None = Field(default=None, exclude_if=lambda value: value is None)


class StaffTicketDetail(TicketDetail):
    assignee_id: int | None
    diagnosis: str | None


class RecentTicket(BaseModel):
    public_id: str
    title: str
    priority: TicketPriority
    status: TicketStatus
    assignee_name: str | None


class TicketCommentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: Annotated[str, StringConstraints(strip_whitespace=True)] = Field(
        min_length=1, max_length=10_000, pattern=r"^[^\x00]+$"
    )


class TicketCommentResponse(BaseModel):
    id: int
    author_id: int
    author_name: str
    author_role: UserRole
    content: str
    created_at: datetime


class TicketHistoryValues(BaseModel):
    category_id: int | None = None
    assignee_id: int | None = None
    priority: TicketPriority | None = None
    status: TicketStatus | None = None
    first_response_at: datetime | None = None
    resolved_at: datetime | None = None
    diagnosis: str | None = None
    solution: str | None = None


class TicketActivity(BaseModel):
    event_type: TicketEventType | Literal["COMMENT", "NOTE"]
    author_name: str
    created_at: datetime
    internal: bool


class TicketHistoryEntry(TicketActivity):
    previous_values: TicketHistoryValues | None
    new_values: TicketHistoryValues | None
    content: str | None


class RecentTicketActivity(TicketActivity):
    public_id: str
    title: str


class TicketFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: TicketStatus | None = None
    priority: TicketPriority | None = None
    category_id: int | None = Field(default=None, gt=0, le=2_147_483_647)
    queue: Literal["available", "mine"] | None = None
    q: Annotated[str, StringConstraints(strip_whitespace=True)] | None = Field(
        default=None, min_length=1, max_length=100, pattern=r"^[^\x00]+$"
    )
    limit: int = Field(default=50, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=2_147_483_647)


class TicketAssignment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    technician_id: int = Field(strict=True, gt=0, le=2_147_483_647)


class TicketPriorityChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    priority: TicketPriority


class TicketDiagnosis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    diagnosis: Annotated[str, StringConstraints(strip_whitespace=True)] = Field(
        min_length=1, max_length=10_000, pattern=r"^[^\x00]+$"
    )


class TicketStatusChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: TicketStatus
    solution: Annotated[str, StringConstraints(strip_whitespace=True)] | None = Field(
        default=None, min_length=1, max_length=10_000, pattern=r"^[^\x00]+$"
    )

    @model_validator(mode="after")
    def validate_solution(self) -> "TicketStatusChange":
        if self.status == TicketStatus.RESOLVED and self.solution is None:
            raise ValueError("Informe uma solução para resolver o chamado.")
        if self.status != TicketStatus.RESOLVED and self.solution is not None:
            raise ValueError("A solução deve ser informada ao resolver o chamado.")
        return self
