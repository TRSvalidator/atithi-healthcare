"""In-memory ticket store and outbound message log.

Deliberately process-local for V1; the `TicketStore` methods are the seam where
a real datastore (Postgres) is introduced.
"""

from __future__ import annotations

import itertools
import threading
from collections.abc import Iterable
from datetime import datetime

from app.core.models import Department, Ticket, TicketStatus, utcnow


class OutboundMessage(dict):
    """A WhatsApp message the platform would send to a patient."""


class TicketStore:
    def __init__(self) -> None:
        self._tickets: dict[str, Ticket] = {}
        self._outbound: list[dict] = []
        self._counter = itertools.count(1)
        self._lock = threading.Lock()

    # -- tickets -----------------------------------------------------------
    def next_id(self) -> str:
        return f"ATH-{next(self._counter):05d}"

    def add(self, ticket: Ticket) -> Ticket:
        with self._lock:
            self._tickets[ticket.id] = ticket
        return ticket

    def get(self, ticket_id: str) -> Ticket | None:
        return self._tickets.get(ticket_id)

    def list(
        self,
        department: Department | None = None,
        status: TicketStatus | None = None,
    ) -> list[Ticket]:
        tickets: Iterable[Ticket] = self._tickets.values()
        if department is not None:
            tickets = (t for t in tickets if t.department is department)
        if status is not None:
            tickets = (t for t in tickets if t.status is status)
        return sorted(tickets, key=lambda t: t.created_at, reverse=True)

    def open_tickets(self) -> list[Ticket]:
        return [t for t in self._tickets.values() if t.status is TicketStatus.OPEN]

    def acknowledge(self, ticket_id: str, actor: str) -> Ticket | None:
        with self._lock:
            ticket = self._tickets.get(ticket_id)
            if ticket is None or ticket.status not in (
                TicketStatus.OPEN,
                TicketStatus.ESCALATED,
            ):
                return None
            ticket.status = TicketStatus.ACKNOWLEDGED
            ticket.acknowledged_at = utcnow()
            ticket.notes.append(f"Acknowledged by {actor}")
            return ticket

    def resolve(self, ticket_id: str, actor: str) -> Ticket | None:
        with self._lock:
            ticket = self._tickets.get(ticket_id)
            if ticket is None or ticket.status is TicketStatus.RESOLVED:
                return None
            ticket.status = TicketStatus.RESOLVED
            ticket.resolved_at = utcnow()
            ticket.notes.append(f"Resolved by {actor}")
            return ticket

    def escalate(self, ticket_id: str, to: str, at: datetime | None = None) -> Ticket | None:
        with self._lock:
            ticket = self._tickets.get(ticket_id)
            if ticket is None or ticket.status is not TicketStatus.OPEN:
                return None
            ticket.status = TicketStatus.ESCALATED
            ticket.escalated_at = at or utcnow()
            ticket.escalated_to = to
            ticket.notes.append(f"SLA breached — escalated to {to}")
            return ticket

    # -- outbound ----------------------------------------------------------
    def log_outbound(self, to: str, body: str, ticket_id: str | None = None) -> dict:
        message = {
            "to": to,
            "body": body,
            "ticket_id": ticket_id,
            "sent_at": utcnow(),
        }
        with self._lock:
            self._outbound.append(message)
        return message

    def outbound(self, to: str | None = None) -> list[dict]:
        if to is None:
            return list(self._outbound)
        return [m for m in self._outbound if m["to"] == to]

    def reset(self) -> None:
        with self._lock:
            self._tickets.clear()
            self._outbound.clear()
            self._counter = itertools.count(1)


store = TicketStore()
