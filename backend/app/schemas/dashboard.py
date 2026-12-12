from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from ..models import TicketPriority, TicketStatus
from .ticket import RecentTicket, RecentTicketActivity

DashboardId = Annotated[int, Field(gt=0, le=2_147_483_647)]


class ReportFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    period: Literal["7", "30", "90", "all"] = "30"
    category_id: DashboardId | None = None
    priority: TicketPriority | None = None
    technician: DashboardId | Literal["none"] | None = None


class StatusCount(BaseModel):
    status: TicketStatus
    total: int


class PriorityCount(BaseModel):
    priority: TicketPriority
    total: int


class CategoryCount(BaseModel):
    category_id: int
    name: str
    total: int


class TechnicianCount(BaseModel):
    technician_id: int | None
    name: str
    total: int


class DailyCount(BaseModel):
    day: date
    total: int


class SlaMetrics(BaseModel):
    active: int
    on_time: int
    percentage: int | None


class OverviewMetrics(BaseModel):
    total: int
    opened: int
    in_progress: int
    resolved_today: int
    by_status: list[StatusCount]
    sla: SlaMetrics | None = Field(default=None, exclude_if=lambda value: value is None)


class SlaPolicy(BaseModel):
    priority: TicketPriority
    first_response_minutes: int
    resolution_minutes: int


class DashboardOverview(BaseModel):
    metrics: OverviewMetrics
    recent_tickets: list[RecentTicket]
    recent_activity: list[RecentTicketActivity]
    sla_policies: list[SlaPolicy] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


class ReportMetrics(BaseModel):
    total: int
    opened: int
    in_progress: int
    resolved: int
    critical: int
    mean_resolution_hours: float | None
    by_status: list[StatusCount]
    by_category: list[CategoryCount]
    by_priority: list[PriorityCount]
    by_technician: list[TechnicianCount]
    by_day: list[DailyCount]
    sla_policies: list[SlaPolicy]
