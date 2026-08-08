import pytest

from app.core.intents import classify, detect_language, extract_pain_score
from app.core.models import Department, Language, Priority, Track


@pytest.mark.parametrize(
    ("message", "intent", "department", "priority"),
    [
        ("I can't breathe", "medical_emergency", Department.RAPID_RESPONSE, Priority.CRITICAL),
        ("My IV is beeping", "device_alarm", Department.NURSING, Priority.URGENT),
        (
            "Can I get an extra blanket?",
            "housekeeping_request",
            Department.HOUSEKEEPING,
            Priority.ROUTINE,
        ),
        ("AC is too cold", "maintenance_request", Department.MAINTENANCE, Priority.ROUTINE),
        (
            "When is doctor visiting?",
            "doctor_schedule",
            Department.AI_ASSISTANT,
            Priority.INFORMATIONAL,
        ),
        ("Can I get lunch soon", "food_request", Department.DIETARY, Priority.ROUTINE),
        (
            "Do I need fasting before admission?",
            "pre_admission",
            Department.FRONT_DESK,
            Priority.ROUTINE,
        ),
    ],
)
def test_classifies_core_intents(message, intent, department, priority):
    result = classify(message)
    assert result.intent == intent
    assert result.department is department
    assert result.priority is priority


def test_emergency_outranks_service_request_in_same_message():
    result = classify("The AC is too cold and I can't breathe")
    assert result.priority is Priority.CRITICAL
    assert result.track is Track.CLINICAL


def test_unknown_message_falls_back_to_front_desk():
    result = classify("Hello there")
    assert result.intent == "unclassified"
    assert result.department is Department.FRONT_DESK
    assert result.confidence < 0.5


@pytest.mark.parametrize(
    ("message", "language"),
    [
        ("Can I get water", Language.ENGLISH),
        ("Doctor kab aayenge?", Language.HINGLISH),
        ("मुझे कंबल चाहिए", Language.HINDI),
    ],
)
def test_detects_language(message, language):
    assert detect_language(message) is language


def test_hinglish_request_routes_like_english():
    result = classify("Mujhe ek extra kambal chahiye")
    assert result.department is Department.HOUSEKEEPING
    assert result.language is Language.HINGLISH


def test_high_pain_score_upgrades_priority():
    assert extract_pain_score("my pain is 8 today") == 8
    assert classify("my pain is 8 today").priority is Priority.CRITICAL
    assert classify("my pain is 2 today").priority is Priority.URGENT


@pytest.mark.parametrize(
    "message",
    [
        "saans lene mein takleef ho rahi hai",
        "सांस लेने में तकलीफ हो रही है",
        "khoon beh raha hai",
        "patient behosh ho gaya",
        "she is having trouble breathing",
    ],
)
def test_emergency_phrasings_reach_rapid_response(message):
    """Phrasings families actually use must never land on a comfort queue."""
    result = classify(message)
    assert result.department is Department.RAPID_RESPONSE
    assert result.priority is Priority.CRITICAL


def test_devanagari_symptoms_route_to_nursing():
    result = classify("मुझे बुखार है")
    assert result.department is Department.NURSING
    assert result.priority is Priority.URGENT
    assert result.language is Language.HINDI
