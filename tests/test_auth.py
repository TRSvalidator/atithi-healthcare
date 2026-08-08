from app.core.store import store


def test_dashboard_redirects_to_login_when_anonymous(anon_client):
    response = anon_client.get("/", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/login"


def test_staff_api_requires_authentication(anon_client):
    assert anon_client.get("/api/tickets").status_code == 401
    assert anon_client.post("/api/escalations/sweep").status_code == 401


def test_login_rejects_bad_credentials(anon_client):
    response = anon_client.post(
        "/auth/login", data={"username": "nurse", "password": "wrong"}
    )
    assert response.status_code == 401


def test_login_grants_session_access(anon_client):
    response = anon_client.post(
        "/auth/login", data={"username": "nurse", "password": "secret"}
    )
    assert response.status_code == 200
    assert response.json() == {"username": "nurse", "role": "staff"}
    assert anon_client.get("/api/tickets").status_code == 200
    assert anon_client.get("/auth/me").json()["username"] == "nurse"

    anon_client.post("/auth/logout")
    assert anon_client.get("/api/tickets").status_code == 401


def test_api_key_authenticates_machine_clients(anon_client, monkeypatch):
    monkeypatch.setenv("STAFF_API_KEY", "duty-device-key")
    assert anon_client.get("/api/tickets").status_code == 401
    assert (
        anon_client.get("/api/tickets", headers={"X-API-Key": "duty-device-key"}).status_code
        == 200
    )


def test_patient_webhook_is_not_behind_staff_auth(anon_client):
    response = anon_client.post(
        "/webhooks/whatsapp",
        data={"From": "whatsapp:+919000000001", "Body": "extra blanket"},
    )
    assert response.status_code == 200


def test_staff_actions_are_audited(client):
    ticket_id = client.post(
        "/webhooks/whatsapp/simulate",
        json={"from": "+919000000001", "body": "My IV is beeping"},
    ).json()["ticket"]["id"]
    client.post(f"/api/tickets/{ticket_id}/acknowledge")
    client.post(f"/api/tickets/{ticket_id}/resolve")

    actions = [entry["action"] for entry in store.audit_log()]
    assert actions == ["resolve", "acknowledge"]
    assert client.get("/api/audit").json()[0]["ticket_id"] == ticket_id
