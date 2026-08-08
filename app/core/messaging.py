"""Outbound messaging policy.

Two paths exist, and mixing them would double-message the patient:

* `record_inline_reply` — the answer returned in the webhook's TwiML response.
  Twilio delivers it, so we only record it.
* `send_proactive` — messages the platform initiates later (SLA escalation
  notices, resolution confirmations), which must go out over the REST API.
"""

from __future__ import annotations

from app.core.store import TicketStore, store
from app.core.whatsapp_client import WhatsAppSender, sender


def record_inline_reply(
    to: str,
    body: str,
    ticket_id: str | None = None,
    ticket_store: TicketStore | None = None,
) -> dict:
    return (ticket_store or store).log_outbound(
        to, body, ticket_id, delivery_status="twiml"
    )


def send_proactive(
    to: str,
    body: str,
    ticket_id: str | None = None,
    ticket_store: TicketStore | None = None,
    whatsapp: WhatsAppSender | None = None,
) -> dict:
    provider_sid, delivery_status = (whatsapp or sender).send(to, body)
    return (ticket_store or store).log_outbound(
        to, body, ticket_id, provider_sid=provider_sid, delivery_status=delivery_status
    )
