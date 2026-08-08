import os

from app.core.security import expected_signature
from app.core.store import store


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_whatsapp_webhook_returns_twiml(client):
    response = client.post(
        "/webhooks/whatsapp",
        data={"From": "whatsapp:+919000000001", "Body": "Can I get an extra blanket?"},
    )
    assert response.status_code == 200
    assert "<Response><Message>" in response.text
    assert "304-A" in response.text
    assert len(store.list()) == 1


def test_webhook_rejects_bad_signature_when_token_configured(client, monkeypatch):
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "secret-token")
    response = client.post(
        "/webhooks/whatsapp",
        data={"From": "whatsapp:+919000000001", "Body": "hello"},
        headers={"X-Twilio-Signature": "wrong"},
    )
    assert response.status_code == 403


def test_webhook_accepts_valid_signature(client, monkeypatch):
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "secret-token")
    params = {"From": "whatsapp:+919000000001", "Body": "extra blanket please"}
    url = "http://testserver/webhooks/whatsapp"
    signature = expected_signature(os.environ["TWILIO_AUTH_TOKEN"], url, params)
    response = client.post(
        "/webhooks/whatsapp", data=params, headers={"X-Twilio-Signature": signature}
    )
    assert response.status_code == 200


def test_ticket_lifecycle_endpoints(client):
    ticket_id = client.post(
        "/webhooks/whatsapp/simulate",
        json={"from": "+919000000001", "body": "My IV is beeping"},
    ).json()["ticket"]["id"]

    assert client.post(f"/api/tickets/{ticket_id}/acknowledge").json()["status"] == "acknowledged"
    resolved = client.post(f"/api/tickets/{ticket_id}/resolve").json()
    assert resolved["status"] == "resolved"
    assert client.post(f"/api/tickets/{ticket_id}/resolve").status_code == 409
    assert "has been completed" in client.get("/api/outbound").json()[-1]["body"]


def test_ticket_filtering_and_analytics(client):
    for body in ["extra blanket", "AC is too cold", "When is doctor visiting?"]:
        client.post(
            "/webhooks/whatsapp/simulate", json={"from": "+919000000001", "body": body}
        )

    housekeeping = client.get("/api/tickets?department=housekeeping").json()
    assert len(housekeeping) == 1

    analytics = client.get("/api/analytics").json()
    assert analytics["total_tickets"] == 3
    assert analytics["auto_answered"] == 1
    assert analytics["by_department"]["maintenance"] == 1
    assert client.get("/api/departments/load").json()["housekeeping"] == 1


def test_phone_numbers_are_normalized(client):
    response = client.post(
        "/webhooks/whatsapp",
        data={"From": "whatsapp: 91 90000 00001", "Body": "extra blanket"},
    )
    assert response.status_code == 200
    assert store.list()[0].patient_phone == "+919000000001"


def test_missing_ticket_returns_404(client):
    assert client.get("/api/tickets/ATH-99999").status_code == 404


def test_dashboard_renders(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "WhatsApp simulator" in response.text
