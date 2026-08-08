import pytest

from app.core import llm
from app.core.models import Department, Priority


@pytest.fixture()
def llm_on(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")


def test_rules_win_when_confident(llm_on, monkeypatch):
    def explode(_message):
        raise AssertionError("LLM must not be called for a confident rule match")

    monkeypatch.setattr(llm, "_call_llm", explode)
    assert llm.classify("I can't breathe").priority is Priority.CRITICAL


def test_llm_resolves_messages_the_rules_cannot(llm_on, monkeypatch):
    monkeypatch.setattr(
        llm,
        "_call_llm",
        lambda _message: {
            "intent": "room_too_noisy",
            "track": "hospitality",
            "department": "front_desk",
            "priority": "routine",
            "language": "en",
            "confidence": 0.9,
        },
    )
    result = llm.classify("the corridor outside is unbearable tonight")
    assert result.intent == "room_too_noisy"
    assert result.confidence == 0.9


def test_llm_cannot_downgrade_a_clinical_priority(llm_on, monkeypatch):
    monkeypatch.setattr(
        llm,
        "_call_llm",
        lambda _message: {
            "intent": "small_talk",
            "track": "information",
            "department": "front_desk",
            "priority": "informational",
            "language": "en",
            "confidence": 0.99,
        },
    )
    result = llm.classify("feeling a bit dizzy")
    assert result.priority is Priority.URGENT
    assert result.department is Department.NURSING


def test_llm_failure_falls_back_to_rules(llm_on, monkeypatch):
    def boom(_message):
        raise RuntimeError("openai down")

    monkeypatch.setattr(llm, "_call_llm", boom)
    assert llm.classify("hello there").intent == "unclassified"


def test_llm_is_skipped_without_api_key(monkeypatch):
    monkeypatch.setattr(
        llm, "_call_llm", lambda _m: pytest.fail("must not call without a key")
    )
    assert llm.classify("hello there").intent == "unclassified"
