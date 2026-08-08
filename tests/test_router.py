from datetime import timedelta

from app.core.models import Department, Priority, TicketStatus, utcnow
from app.core.router import RoutingEngine
from app.core.store import store

PATIENT = "+919000000001"
HINGLISH_PATIENT = "+919000000002"


def engine() -> RoutingEngine:
    return RoutingEngine(ticket_store=store)


def test_amenity_request_creates_housekeeping_ticket_and_confirms():
    result = engine().handle_message(PATIENT, "Can I get an extra blanket?")
    assert result.ticket.department is Department.HOUSEKEEPING
    assert result.ticket.assignee == "Housekeeping Desk"
    assert result.ticket.status is TicketStatus.OPEN
    assert "304-A" in result.reply
    assert store.outbound(PATIENT)[0]["body"] == result.reply


def test_clinical_alert_is_assigned_to_the_patients_nurse():
    result = engine().handle_message(PATIENT, "My IV is beeping")
    assert result.ticket.department is Department.NURSING
    assert result.ticket.assignee == "Nurse Priya"
    assert result.ticket.priority is Priority.URGENT


def test_schedule_question_is_auto_answered_without_staff():
    result = engine().handle_message(HINGLISH_PATIENT, "Doctor kab aayenge?")
    assert result.ticket.status is TicketStatus.AUTO_ANSWERED
    assert result.ticket.department is Department.AI_ASSISTANT
    assert "Orthopaedics" in result.reply


def test_dietary_restrictions_are_attached_to_food_requests():
    result = engine().handle_message(PATIENT, "Can I get some lunch?")
    assert "low sodium" in result.reply


def test_emergency_reply_avoids_medical_advice():
    result = engine().handle_message(PATIENT, "I can't breathe")
    assert result.ticket.priority is Priority.CRITICAL
    assert result.ticket.department is Department.RAPID_RESPONSE
    assert "emergency call button" in result.reply


def test_unregistered_number_is_served_as_pre_admission():
    result = engine().handle_message("+919999999999", "How do I reach the hospital?")
    assert result.patient.admission_state == "pre_admission"
    assert result.ticket.department is Department.FRONT_DESK


def test_sla_breach_escalates_to_floor_manager_and_notifies_patient():
    routing = engine()
    ticket = routing.handle_message(PATIENT, "My IV is beeping").ticket
    assert routing.run_escalation_sweep(utcnow()) == []

    later = utcnow() + timedelta(seconds=ticket.sla_seconds + 1)
    escalated = routing.run_escalation_sweep(later)
    assert [t.id for t in escalated] == [ticket.id]
    assert store.get(ticket.id).status is TicketStatus.ESCALATED
    assert store.get(ticket.id).escalated_to == "Floor Manager Rakesh"
    assert "Floor Manager Rakesh" in store.outbound(PATIENT)[-1]["body"]


def test_acknowledged_ticket_is_not_escalated():
    routing = engine()
    ticket = routing.handle_message(PATIENT, "My IV is beeping").ticket
    store.acknowledge(ticket.id, "Nurse Priya")
    later = utcnow() + timedelta(seconds=ticket.sla_seconds + 60)
    assert routing.run_escalation_sweep(later) == []


def test_post_discharge_pain_anomaly_is_flagged():
    result = engine().handle_message(PATIENT, "Follow up: my pain scale is 9 today")
    assert result.ticket.department is Department.TELEHEALTH
    assert result.ticket.priority is Priority.URGENT
    assert any("Anomaly flagged" in note for note in result.ticket.notes)
