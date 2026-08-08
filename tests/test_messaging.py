from datetime import timedelta

from app.core import whatsapp_client
from app.core.messaging import send_proactive
from app.core.models import utcnow
from app.core.router import RoutingEngine
from app.core.store import store

PATIENT = "+919000000001"


class FakeMessages:
    def __init__(self, sid="SM123", status="queued", error=None):
        self.sid, self.status, self.error = sid, status, error
        self.sent = []

    def create(self, from_, to, body):
        if self.error:
            raise self.error
        self.sent.append({"from": from_, "to": to, "body": body})
        return type("Message", (), {"sid": self.sid, "status": self.status})()


class FakeTwilio:
    def __init__(self, messages):
        self.messages = messages


def _configure(monkeypatch, messages):
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "AC123")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "token")
    monkeypatch.setenv("TWILIO_WHATSAPP_FROM", "+14155238886")
    sender = whatsapp_client.WhatsAppSender()
    monkeypatch.setattr(sender, "_get_client", lambda: FakeTwilio(messages))
    return sender


def test_proactive_message_is_delivered_via_twilio(monkeypatch):
    messages = FakeMessages()
    sender = _configure(monkeypatch, messages)
    logged = send_proactive(PATIENT, "Your blanket is on the way", "ATH-1", whatsapp=sender)

    assert messages.sent[0]["to"] == f"whatsapp:{PATIENT}"
    assert messages.sent[0]["from"] == "whatsapp:+14155238886"
    assert logged["provider_sid"] == "SM123"
    assert logged["delivery_status"] == "queued"


def test_delivery_failure_is_recorded_without_raising(monkeypatch):
    sender = _configure(monkeypatch, FakeMessages(error=RuntimeError("twilio 500")))
    logged = send_proactive(PATIENT, "hello", "ATH-1", whatsapp=sender)
    assert logged["delivery_status"] == "failed"
    assert logged["provider_sid"] is None


def test_inline_webhook_reply_is_not_sent_twice(monkeypatch):
    messages = FakeMessages()
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "AC123")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "token")
    monkeypatch.setenv("TWILIO_WHATSAPP_FROM", "+14155238886")
    monkeypatch.setattr(whatsapp_client.sender, "_get_client", lambda: FakeTwilio(messages))

    RoutingEngine().handle_message(PATIENT, "Can I get an extra blanket?")
    assert messages.sent == []
    assert store.outbound(PATIENT)[0]["delivery_status"] == "twiml"


def test_escalation_notice_is_sent_proactively(monkeypatch):
    messages = FakeMessages()
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "AC123")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "token")
    monkeypatch.setenv("TWILIO_WHATSAPP_FROM", "+14155238886")
    monkeypatch.setattr(whatsapp_client.sender, "_get_client", lambda: FakeTwilio(messages))

    routing = RoutingEngine()
    ticket = routing.handle_message(PATIENT, "My IV is beeping").ticket
    routing.run_escalation_sweep(utcnow() + timedelta(seconds=ticket.sla_seconds + 1))

    assert len(messages.sent) == 1
    assert "Floor Manager Rakesh" in messages.sent[0]["body"]


def test_messages_are_only_logged_without_credentials():
    logged = send_proactive(PATIENT, "no twilio configured")
    assert logged["delivery_status"] == "logged"
    assert logged["provider_sid"] is None
