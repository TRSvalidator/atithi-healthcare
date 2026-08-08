"""Staff-facing ticket APIs backing the departmental dashboards."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.analytics import department_load, summarize
from app.core.auth import StaffUser, current_staff
from app.core.messaging import send_proactive
from app.core.models import Department, Ticket, TicketStatus
from app.core.router import engine
from app.core.store import store

router = APIRouter(prefix="/api", tags=["staff"])


@router.get("/tickets", response_model=list[Ticket])
async def list_tickets(
    department: Department | None = None,
    status: TicketStatus | None = None,
    limit: int = Query(100, ge=1, le=500),
    staff: StaffUser = Depends(current_staff),
) -> list[Ticket]:
    return store.list(department=department, status=status)[:limit]


@router.get("/tickets/{ticket_id}", response_model=Ticket)
async def get_ticket(
    ticket_id: str, staff: StaffUser = Depends(current_staff)
) -> Ticket:
    ticket = store.get(ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return ticket


@router.post("/tickets/{ticket_id}/acknowledge", response_model=Ticket)
async def acknowledge(
    ticket_id: str, staff: StaffUser = Depends(current_staff)
) -> Ticket:
    ticket = store.acknowledge(ticket_id, staff.username)
    if ticket is None:
        raise HTTPException(status_code=409, detail="Ticket cannot be acknowledged")
    store.record_audit(staff.username, "acknowledge", ticket_id)
    return ticket


@router.post("/tickets/{ticket_id}/resolve", response_model=Ticket)
async def resolve(ticket_id: str, staff: StaffUser = Depends(current_staff)) -> Ticket:
    ticket = store.resolve(ticket_id, staff.username)
    if ticket is None:
        raise HTTPException(status_code=409, detail="Ticket cannot be resolved")
    store.record_audit(staff.username, "resolve", ticket_id)
    send_proactive(
        ticket.patient_phone,
        f"Your request ({ticket.intent.replace('_', ' ')}) for room "
        f"{ticket.room} has been completed. Anything else we can help with?",
        ticket.id,
    )
    return ticket


@router.post("/escalations/sweep", response_model=list[Ticket])
async def sweep(staff: StaffUser = Depends(current_staff)) -> list[Ticket]:
    """Manually trigger the SLA sweep (also runs on a background timer)."""
    return engine.run_escalation_sweep()


@router.get("/analytics")
async def analytics(staff: StaffUser = Depends(current_staff)) -> dict:
    return summarize()


@router.get("/departments/load")
async def load(staff: StaffUser = Depends(current_staff)) -> dict[str, int]:
    return department_load()


@router.get("/outbound")
async def outbound(
    to: str | None = None, staff: StaffUser = Depends(current_staff)
) -> list[dict]:
    return store.outbound(to)


@router.get("/audit")
async def audit(
    limit: int = Query(100, ge=1, le=500), staff: StaffUser = Depends(current_staff)
) -> list[dict]:
    return store.audit_log(limit)
