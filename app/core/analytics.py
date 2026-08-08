"""Operational analytics: demand patterns and staffing hints."""

from __future__ import annotations

from collections import Counter, defaultdict

from app.core.models import Department, Priority, Ticket, TicketStatus
from app.core.store import TicketStore, store


def _avg(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 1) if values else None


def summarize(ticket_store: TicketStore | None = None) -> dict:
    ticket_store = ticket_store or store
    tickets: list[Ticket] = ticket_store.list()

    by_department = Counter(t.department.value for t in tickets)
    by_priority = Counter(t.priority.value for t in tickets)
    by_status = Counter(t.status.value for t in tickets)
    by_hour: dict[int, Counter] = defaultdict(Counter)
    for ticket in tickets:
        by_hour[ticket.created_at.hour][ticket.department.value] += 1

    ack_latencies = [
        (t.acknowledged_at - t.created_at).total_seconds()
        for t in tickets
        if t.acknowledged_at is not None
    ]
    resolution_latencies = [
        (t.resolved_at - t.created_at).total_seconds()
        for t in tickets
        if t.resolved_at is not None
    ]

    total = len(tickets)
    auto = by_status.get(TicketStatus.AUTO_ANSWERED.value, 0)
    escalations = by_status.get(TicketStatus.ESCALATED.value, 0)

    peak_hour = max(by_hour, key=lambda h: sum(by_hour[h].values()), default=None)
    busiest_department = by_department.most_common(1)
    recommendations: list[str] = []
    if peak_hour is not None and busiest_department:
        dept, count = busiest_department[0]
        recommendations.append(
            f"Peak volume at {peak_hour:02d}:00 UTC — staff {dept} for {count} "
            "concurrent requests."
        )
    if escalations:
        recommendations.append(
            f"{escalations} SLA breach(es) auto-escalated; review duty-device "
            "acknowledgement on the affected floors."
        )
    if total and auto / total < 0.2:
        recommendations.append(
            "Under 20% of traffic is auto-answered — expand the FAQ/schedule "
            "knowledge base to further reduce staff load."
        )

    return {
        "total_tickets": total,
        "auto_answered": auto,
        "auto_answer_rate": round(auto / total, 2) if total else 0.0,
        "critical_open": len(
            [
                t
                for t in tickets
                if t.priority is Priority.CRITICAL and t.status is TicketStatus.OPEN
            ]
        ),
        "escalations": escalations,
        "by_department": dict(by_department),
        "by_priority": dict(by_priority),
        "by_status": dict(by_status),
        "requests_by_hour": {
            str(hour): dict(counts) for hour, counts in sorted(by_hour.items())
        },
        "avg_acknowledge_seconds": _avg(ack_latencies),
        "avg_resolution_seconds": _avg(resolution_latencies),
        "recommendations": recommendations,
    }


def department_load(ticket_store: TicketStore | None = None) -> dict[str, int]:
    ticket_store = ticket_store or store
    return {
        dept.value: len(ticket_store.list(department=dept, status=TicketStatus.OPEN))
        for dept in Department
    }
