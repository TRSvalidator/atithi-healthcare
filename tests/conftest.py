import os

os.environ.setdefault("DATABASE_URL", "sqlite://")  # in-memory, per test run

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.store import store  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def clean_store():
    store.reset()
    yield
    store.reset()


@pytest.fixture(autouse=True)
def no_external_services(monkeypatch):
    """Tests never reach Twilio or OpenAI unless they opt in explicitly."""
    for variable in (
        "TWILIO_ACCOUNT_SID",
        "TWILIO_AUTH_TOKEN",
        "TWILIO_WHATSAPP_FROM",
        "OPENAI_API_KEY",
        "STAFF_API_KEY",
    ):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setenv("STAFF_USERS", "nurse:secret:staff")


@pytest.fixture()
def client(monkeypatch):
    """Authenticated staff client (auth itself is covered in test_auth.py)."""
    monkeypatch.setenv("STAFF_AUTH_DISABLED", "1")
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def anon_client():
    with TestClient(app) as test_client:
        yield test_client
