from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..dependencies.auth import get_current_user, require_roles
from ..dependencies.database import get_db
from ..models import User, UserRole
from ..schemas.dashboard import DashboardOverview, ReportFilters, ReportMetrics
from ..services.dashboard import get_dashboard_overview, get_report_metrics

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])
DatabaseSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Administrator = Annotated[User, Depends(require_roles(UserRole.ADMIN))]


@router.get("/overview")
def read_overview(session: DatabaseSession, user: CurrentUser) -> DashboardOverview:
    return get_dashboard_overview(session, user)


@router.get("/reports")
def read_reports(
    session: DatabaseSession, user: Administrator, filters: Annotated[ReportFilters, Query()],
) -> ReportMetrics:
    return get_report_metrics(session, user, filters)
