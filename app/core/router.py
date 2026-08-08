"""The routing hub: turns an inbound patient message into a routed ticket."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.core.his import HISClient, his_client
from app.core.intents import extract_pain_score
from app.core.llm import classify
from app.core.messaging import record_inline_reply, send_proactive
from app.core.models import (
    Classification,
    Department,
    Language,
    Patient,
    Priority,
    Ticket,
    TicketStatus,
    Track,
    utcnow,
)
from app.core.replies import compose_escalation_notice, compose_reply
from app.core.store import TicketStore, store

#: Who a request is assigned to, by department.
_DEPARTMENT_DESKS: dict[Department, str] = {
    Department.HOUSEKEEPING: "Housekeeping Desk",
    Department.DIETARY: "Dietary Desk",
    Department.MAINTENANCE: "Maintenance Desk",
    Department.FRONT_DESK: "Front Desk",
    Department.TELEHEALTH: "Telehealth Team",
    Department.RAPID_RESPONSE: "Rapid Response Team",
    Department.AI_ASSISTANT: "Atithi AI",
}


@dataclass
class RoutingResult:
    classification: Classification
    ticket: Ticket
    reply: str
    patient: Patient


class RoutingEngine:
    def __init__(
        self,
        ticket_store: TicketStore | None = None,
        his: HISClient | None = None,
    ) -> None:
        self.store = ticket_store or store
        self.his = his or his_client

    # -- helpers -----------------------------------------------------------
    def _assignee(self, classification: Classification, patient: Patient) -> str:
        if classification.department is Department.NURSING:
            return patient.assigned_nurse
        return _DEPARTMENT_DESKS[classification.department]

    def _unknown_patient(self, phone: str) -> Patient:
        """Unregistered numbers are still served, as pre-admission enquiries."""
        return Patient(
            phone=phone,
            name="Unregistered caller",
            room="N/A",
            ward="Front Desk",
            language=Language.ENGLISH,
            assigned_nurse="Unassigned",
            floor_manager="Floor Manager on duty",
            admission_state="pre_admission",
        )

    def _auto_answer(self, classification: Classification, patient: Patient) -> str | None:
        if not classification.auto_answerable:
            return None
        if classification.intent == "doctor_schedule":
            return self.his.next_doctor_round(patient)
        return None

    # -- main entrypoint ---------------------------------------------------
    def handle_message(self, phone: str, body: str) -> RoutingResult:
        patient = self.his.get_patient(phone) or self._unknown_patient(phone)
        classification = classify(body)
        classification.language = (
            classification.language
            if classification.language is not Language.ENGLISH
            else patient.language
        )

        auto_answer = self._auto_answer(classification, patient)
        reply = compose_reply(classification, patient, auto_answer)

        status = (
            TicketStatus.AUTO_ANSWERED if auto_answer else TicketStatus.OPEN
        )
        ticket = Ticket(
            id=self.store.next_id(),
            patient_phone=patient.phone,
            patient_name=patient.name,
            room=patient.room,
            ward=patient.ward,
            message=body,
            intent=classification.intent,
            track=classification.track,
            department=classification.department,
            priority=classification.priority,
            language=classification.language,
            status=status,
            assignee=self._assignee(classification, patient),
            reply=reply,
        )
        if classification.track is Track.POST_DISCHARGE:
            score = extract_pain_score(body)
            if score is not None:
                ticket.notes.append(f"Reported pain score: {score}/10")
                if score >= 7:
                    ticket.priority = Priority.URGENT
                    ticket.notes.append("Anomaly flagged for telehealth review")

        self.store.add(ticket)
        record_inline_reply(patient.phone, reply, ticket.id, self.store)
        return RoutingResult(classification, ticket, reply, patient)

    # -- SLA ---------------------------------------------------------------
    def run_escalation_sweep(self, now: datetime | None = None) -> list[Ticket]:
        """Escalate unacknowledged tickets past their SLA to the floor manager."""
        now = now or utcnow()
        escalated: list[Ticket] = []
        for ticket in self.store.open_tickets():
            if not ticket.sla_deadline_breached(now):
                continue
            patient = self.his.get_patient(ticket.patient_phone) or self._unknown_patient(
                ticket.patient_phone
            )
            updated = self.store.escalate(ticket.id, patient.floor_manager, now)
            if updated is None:
                continue
            send_proactive(
                patient.phone,
                compose_escalation_notice(patient),
                ticket.id,
                self.store,
            )
            self.store.record_audit(
                "system", "sla_escalation", ticket.id, f"Escalated to {patient.floor_manager}"
            )
            escalated.append(updated)
        return escalated


engine = RoutingEngine()
