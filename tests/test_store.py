from datetime import timedelta

from app.core.models import Department, TicketStatus, utcnow
from app.core.router import RoutingEngine
from app.core.store import TicketStore, store

PATIENT = "+919000000001"


def test_tickets_survive_a_new_store_instance():
    ticket = RoutingEngine().handle_message(PATIENT, "extra blanket please").ticket
    reloaded = TicketStore().get(ticket.id)

    assert reloaded is not None
    assert reloaded.department is Department.HOUSEKEEPING
    assert reloaded.created_at.tzinfo is not None
    assert reloaded.notes == []


def test_ticket_ids_continue_across_instances():
    RoutingEngine().handle_message(PATIENT, "extra blanket please")
    assert TicketStore().next_id() == "ATH-00002"


def test_notes_round_trip_through_the_database():
    ticket = RoutingEngine().handle_message(PATIENT, "My IV is beeping").ticket
    store.acknowledge(ticket.id, "Nurse Priya")
    assert store.get(ticket.id).notes == ["Acknowledged by Nurse Priya"]


def test_status_transitions_are_rejected_when_invalid():
    ticket = RoutingEngine().handle_message(PATIENT, "extra blanket please").ticket
    assert store.resolve(ticket.id, "staff") is not None
    assert store.resolve(ticket.id, "staff") is None
    assert store.escalate(ticket.id, "manager") is None


def test_escalation_timestamps_persist():
    routing = RoutingEngine()
    ticket = routing.handle_message(PATIENT, "My IV is beeping").ticket
    at = utcnow() + timedelta(seconds=ticket.sla_seconds + 5)
    routing.run_escalation_sweep(at)

    stored = store.get(ticket.id)
    assert stored.status is TicketStatus.ESCALATED
    assert stored.escalated_at is not None
