"""Staff-facing ticket APIs backing the departmental dashboards."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.core.analytics import department_load, summarize
from app.core.models import Department, Ticket, TicketStatus
from app.core.router import engine
from app.core.store import store

router = APIRouter(prefix="/api", tags=["staff"])


@router.get("/tickets", response_model=list[Ticket])
async def list_tickets(
    department: Department | None = None,
    status: TicketStatus | None = None,
    limit: int = Query(100, ge=1, le=500),
) -> list[Ticket]:
    return store.list(department=department, status=status)[:limit]


@router.get("/tickets/{ticket_id}", response_model=Ticket)
async def get_ticket(ticket_id: str) -> Ticket:
    ticket = store.get(ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return ticket


@router.post("/tickets/{ticket_id}/acknowledge", response_model=Ticket)
async def acknowledge(ticket_id: str, actor: str = "staff") -> Ticket:
    ticket = store.acknowledge(ticket_id, actor)
    if ticket is None:
        raise HTTPException(status_code=409, detail="Ticket cannot be acknowledged")
    return ticket


@router.post("/tickets/{ticket_id}/resolve", response_model=Ticket)
async def resolve(ticket_id: str, actor: str = "staff") -> Ticket:
    ticket = store.resolve(ticket_id, actor)
    if ticket is None:
        raise HTTPException(status_code=409, detail="Ticket cannot be resolved")
    store.log_outbound(
        ticket.patient_phone,
        f"Your request ({ticket.intent.replace('_', ' ')}) for room "
        f"{ticket.room} has been completed. Anything else we can help with?",
        ticket.id,
    )
    return ticket


@router.post("/escalations/sweep", response_model=list[Ticket])
async def sweep() -> list[Ticket]:
    """Manually trigger the SLA sweep (also runs on a background timer)."""
    return engine.run_escalation_sweep()


@router.get("/analytics")
async def analytics() -> dict:
    return summarize()


@router.get("/departments/load")
async def load() -> dict[str, int]:
    return department_load()


@router.get("/outbound")
async def outbound(to: str | None = None) -> list[dict]:
    return store.outbound(to)
