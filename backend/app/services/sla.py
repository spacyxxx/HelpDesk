from datetime import datetime

from sqlalchemy import ColumnElement, DateTime, case, func, literal
from sqlalchemy.orm import InstrumentedAttribute

from ..models import Ticket
from ..schemas.ticket import SlaMilestone, SlaState, TicketSla


def ticket_sla_states(
    at: datetime | None = None,
) -> tuple[ColumnElement[str], ColumnElement[str]]:
    """Use one PostgreSQL statement clock for both milestones and every visible row."""
    now = func.statement_timestamp(type_=DateTime(timezone=True)) if at is None else literal(at)

    def state(
        due: InstrumentedAttribute[datetime], done: InstrumentedAttribute[datetime | None],
    ) -> ColumnElement[str]:
        # EXTRACT keeps fractional seconds, including at the 20% boundary.
        remaining = func.extract("epoch", due - now)
        duration = func.extract("epoch", due - Ticket.created_at)
        return case(
            (func.coalesce(done, now) > due, SlaState.BREACHED.value),
            (done.is_not(None), SlaState.ON_TIME.value),
            (remaining * 5 <= duration, SlaState.AT_RISK.value),
            else_=SlaState.ON_TIME.value,
        )

    return (
        state(Ticket.first_response_due_at, Ticket.first_response_at),
        state(Ticket.resolution_due_at, Ticket.resolved_at),
    )


def ticket_sla(ticket: Ticket, response: str, resolution: str) -> TicketSla:
    states = (response, resolution)
    worst = next(
        level for level in (SlaState.BREACHED, SlaState.AT_RISK, SlaState.ON_TIME)
        if level in states
    )
    return TicketSla(
        state=worst,
        first_response=SlaMilestone(due_at=ticket.first_response_due_at, state=SlaState(response)),
        resolution=SlaMilestone(due_at=ticket.resolution_due_at, state=SlaState(resolution)),
    )
