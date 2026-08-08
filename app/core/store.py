"""Database-backed ticket store, outbound message log and audit trail.

The public interface is unchanged from the in-memory V1 store; every method now
runs in a short SQLAlchemy session so the app can scale to multiple workers.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select

from app.core.db import AuditRow, OutboundRow, SessionLocal, TicketRow, init_db
from app.core.models import (
    Department,
    Language,
    Priority,
    Ticket,
    TicketStatus,
    Track,
    utcnow,
)

_NOTE_SEPARATOR = "\n"


def _aware(value: datetime | None) -> datetime | None:
    """SQLite drops tzinfo; normalise everything back to UTC-aware."""
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _to_model(row: TicketRow) -> Ticket:
    return Ticket(
        id=row.id,
        patient_phone=row.patient_phone,
        patient_name=row.patient_name,
        room=row.room,
        ward=row.ward,
        message=row.message,
        intent=row.intent,
        track=Track(row.track),
        department=Department(row.department),
        priority=Priority(row.priority),
        language=Language(row.language),
        status=TicketStatus(row.status),
        assignee=row.assignee,
        reply=row.reply,
        created_at=_aware(row.created_at),
        acknowledged_at=_aware(row.acknowledged_at),
        resolved_at=_aware(row.resolved_at),
        escalated_at=_aware(row.escalated_at),
        escalated_to=row.escalated_to,
        notes=[note for note in (row.notes or "").split(_NOTE_SEPARATOR) if note],
    )


def _to_row(ticket: Ticket, seq: int) -> TicketRow:
    return TicketRow(
        id=ticket.id,
        seq=seq,
        patient_phone=ticket.patient_phone,
        patient_name=ticket.patient_name,
        room=ticket.room,
        ward=ticket.ward,
        message=ticket.message,
        intent=ticket.intent,
        track=ticket.track.value,
        department=ticket.department.value,
        priority=ticket.priority.value,
        language=ticket.language.value,
        status=ticket.status.value,
        assignee=ticket.assignee,
        reply=ticket.reply,
        created_at=ticket.created_at,
        acknowledged_at=ticket.acknowledged_at,
        resolved_at=ticket.resolved_at,
        escalated_at=ticket.escalated_at,
        escalated_to=ticket.escalated_to,
        notes=_NOTE_SEPARATOR.join(ticket.notes),
    )


class TicketStore:
    def __init__(self) -> None:
        init_db()

    # -- tickets -----------------------------------------------------------
    def next_id(self) -> str:
        with SessionLocal() as session:
            highest = session.scalar(select(func.max(TicketRow.seq))) or 0
        return f"ATH-{highest + 1:05d}"

    def add(self, ticket: Ticket) -> Ticket:
        with SessionLocal() as session:
            highest = session.scalar(select(func.max(TicketRow.seq))) or 0
            session.add(_to_row(ticket, highest + 1))
            session.commit()
        return ticket

    def get(self, ticket_id: str) -> Ticket | None:
        with SessionLocal() as session:
            row = session.get(TicketRow, ticket_id)
            return _to_model(row) if row else None

    def list(
        self,
        department: Department | None = None,
        status: TicketStatus | None = None,
    ) -> list[Ticket]:
        query = select(TicketRow).order_by(TicketRow.created_at.desc(), TicketRow.seq.desc())
        if department is not None:
            query = query.where(TicketRow.department == department.value)
        if status is not None:
            query = query.where(TicketRow.status == status.value)
        with SessionLocal() as session:
            return [_to_model(row) for row in session.scalars(query)]

    def open_tickets(self) -> list[Ticket]:
        return self.list(status=TicketStatus.OPEN)

    def _transition(
        self,
        ticket_id: str,
        allowed: tuple[TicketStatus, ...],
        new_status: TicketStatus,
        note: str,
        timestamp_field: str,
        at: datetime | None = None,
        escalated_to: str | None = None,
    ) -> Ticket | None:
        with SessionLocal() as session:
            row = session.get(TicketRow, ticket_id, with_for_update=False)
            if row is None or TicketStatus(row.status) not in allowed:
                return None
            row.status = new_status.value
            setattr(row, timestamp_field, at or utcnow())
            if escalated_to is not None:
                row.escalated_to = escalated_to
            row.notes = _NOTE_SEPARATOR.join(
                [n for n in (row.notes or "").split(_NOTE_SEPARATOR) if n] + [note]
            )
            session.commit()
            return _to_model(row)

    def acknowledge(self, ticket_id: str, actor: str) -> Ticket | None:
        return self._transition(
            ticket_id,
            (TicketStatus.OPEN, TicketStatus.ESCALATED),
            TicketStatus.ACKNOWLEDGED,
            f"Acknowledged by {actor}",
            "acknowledged_at",
        )

    def resolve(self, ticket_id: str, actor: str) -> Ticket | None:
        return self._transition(
            ticket_id,
            (
                TicketStatus.OPEN,
                TicketStatus.ACKNOWLEDGED,
                TicketStatus.ESCALATED,
                TicketStatus.AUTO_ANSWERED,
            ),
            TicketStatus.RESOLVED,
            f"Resolved by {actor}",
            "resolved_at",
        )

    def escalate(self, ticket_id: str, to: str, at: datetime | None = None) -> Ticket | None:
        return self._transition(
            ticket_id,
            (TicketStatus.OPEN,),
            TicketStatus.ESCALATED,
            f"SLA breached — escalated to {to}",
            "escalated_at",
            at=at,
            escalated_to=to,
        )

    # -- outbound ----------------------------------------------------------
    def log_outbound(
        self,
        to: str,
        body: str,
        ticket_id: str | None = None,
        provider_sid: str | None = None,
        delivery_status: str = "logged",
    ) -> dict:
        row = OutboundRow(
            to=to,
            body=body,
            ticket_id=ticket_id,
            sent_at=utcnow(),
            provider_sid=provider_sid,
            delivery_status=delivery_status,
        )
        with SessionLocal() as session:
            session.add(row)
            session.commit()
            return self._outbound_dict(row)

    @staticmethod
    def _outbound_dict(row: OutboundRow) -> dict:
        return {
            "to": row.to,
            "body": row.body,
            "ticket_id": row.ticket_id,
            "sent_at": _aware(row.sent_at),
            "provider_sid": row.provider_sid,
            "delivery_status": row.delivery_status,
        }

    def outbound(self, to: str | None = None) -> list[dict]:
        query = select(OutboundRow).order_by(OutboundRow.id)
        if to is not None:
            query = query.where(OutboundRow.to == to)
        with SessionLocal() as session:
            return [self._outbound_dict(row) for row in session.scalars(query)]

    # -- audit -------------------------------------------------------------
    def record_audit(
        self, actor: str, action: str, ticket_id: str | None = None, detail: str = ""
    ) -> None:
        with SessionLocal() as session:
            session.add(
                AuditRow(
                    at=utcnow(),
                    actor=actor,
                    action=action,
                    ticket_id=ticket_id,
                    detail=detail,
                )
            )
            session.commit()

    def audit_log(self, limit: int = 200) -> list[dict]:
        query = select(AuditRow).order_by(AuditRow.id.desc()).limit(limit)
        with SessionLocal() as session:
            return [
                {
                    "at": _aware(row.at),
                    "actor": row.actor,
                    "action": row.action,
                    "ticket_id": row.ticket_id,
                    "detail": row.detail,
                }
                for row in session.scalars(query)
            ]

    def reset(self) -> None:
        with SessionLocal() as session:
            for table in (TicketRow, OutboundRow, AuditRow):
                session.query(table).delete()
            session.commit()


store = TicketStore()
