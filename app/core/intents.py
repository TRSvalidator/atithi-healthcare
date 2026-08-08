"""Multilingual intent parsing and priority tagging.

V1 uses a deterministic keyword/rule engine so the routing behaviour is
auditable in a clinical setting: every classification reports the terms that
produced it. The engine is designed so that an LLM classifier can be swapped in
behind the same `classify()` signature.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from app.core.models import Classification, Department, Language, Priority, Track


@dataclass(frozen=True)
class IntentRule:
    intent: str
    track: Track
    department: Department
    priority: Priority
    terms: tuple[str, ...]
    auto_answerable: bool = False
    weight: float = 1.0
    extra: tuple[str, ...] = field(default=())


# Ordered by clinical severity: the first highest-scoring rule wins, and
# critical rules are evaluated before comfort requests.
RULES: tuple[IntentRule, ...] = (
    IntentRule(
        intent="medical_emergency",
        track=Track.CLINICAL,
        department=Department.RAPID_RESPONSE,
        priority=Priority.CRITICAL,
        terms=(
            "can't breathe", "cant breathe", "not breathing", "chest pain",
            "trouble breathing", "breathing difficulty", "short of breath",
            "bleeding", "unconscious", "collapsed", "seizure", "choking",
            "saans nahi", "saans nhi", "saans lene", "saans phool",
            "dam ghut", "seene me dard", "seene mein dard", "behosh",
            "chaati me dard", "emergency", "help me now", "severe pain",
            "bahut dard", "bohot dard", "khoon beh", "khoon nikal",
            "सांस लेने", "साँस लेने", "सीने में दर्द",
            "बेहोश", "खून",
        ),
        weight=3.0,
    ),
    IntentRule(
        intent="device_alarm",
        track=Track.CLINICAL,
        department=Department.NURSING,
        priority=Priority.URGENT,
        terms=(
            "iv is beeping", "iv beeping", "drip beeping", "drip khatam",
            "machine beeping", "monitor beeping", "alarm", "beep",
            "cannula", "catheter", "oxygen mask", "bottle khatam",
        ),
        weight=2.0,
    ),
    IntentRule(
        intent="clinical_symptom",
        track=Track.CLINICAL,
        department=Department.NURSING,
        priority=Priority.URGENT,
        terms=(
            "vomiting", "fever", "dizzy", "nausea", "pain", "dard", "bukhar",
            "ulti", "chakkar", "swelling", "medicine", "dawai", "injection",
            "bathroom help", "cannot walk", "takleef", "tabiyat",
            "दर्द", "बुखार", "उल्टी", "चक्कर", "दवा", "तकलीफ",
        ),
    ),
    IntentRule(
        intent="doctor_schedule",
        track=Track.INFORMATION,
        department=Department.AI_ASSISTANT,
        priority=Priority.INFORMATIONAL,
        terms=(
            "when is doctor", "doctor visit", "doctor round", "rounds",
            "doctor kab", "kab aayenge", "visiting hours", "discharge time",
            "report ready", "test result", "reports kab",
        ),
        auto_answerable=True,
        weight=1.5,
    ),
    IntentRule(
        intent="food_request",
        track=Track.HOSPITALITY,
        department=Department.DIETARY,
        priority=Priority.ROUTINE,
        terms=(
            "food", "meal", "khana", "breakfast", "lunch", "dinner", "tea",
            "chai", "coffee", "water", "pani", "juice", "diet", "hungry",
            "bhookh",
        ),
    ),
    IntentRule(
        intent="housekeeping_request",
        track=Track.HOSPITALITY,
        department=Department.HOUSEKEEPING,
        priority=Priority.ROUTINE,
        terms=(
            "blanket", "kambal", "pillow", "takiya", "bedsheet", "towel",
            "clean", "safai", "dirty", "washroom", "toilet", "dustbin",
            "extra bed", "soap",
        ),
    ),
    IntentRule(
        intent="maintenance_request",
        track=Track.HOSPITALITY,
        department=Department.MAINTENANCE,
        priority=Priority.ROUTINE,
        terms=(
            "ac is", "ac too", "air conditioning", "ac band", "ac kaam",
            "tv not", "tv nahi", "light", "bulb", "fan", "wifi", "socket",
            "charger point", "hot water", "geyser", "leaking",
        ),
    ),
    IntentRule(
        intent="pre_admission",
        track=Track.PRE_ADMISSION,
        department=Department.FRONT_DESK,
        priority=Priority.ROUTINE,
        terms=(
            "admission", "admit", "fasting", "khali pet", "insurance",
            "paperwork", "documents", "parking", "how do i reach",
            "directions", "wayfinding", "surgery tomorrow", "pre-op",
        ),
        weight=1.5,
    ),
    IntentRule(
        intent="post_discharge_followup",
        track=Track.POST_DISCHARGE,
        department=Department.TELEHEALTH,
        priority=Priority.ROUTINE,
        terms=(
            "pain scale", "follow up", "followup", "after discharge",
            "stitches", "dressing", "since discharge", "home care",
        ),
        weight=1.5,
    ),
    IntentRule(
        intent="billing_query",
        track=Track.INFORMATION,
        department=Department.FRONT_DESK,
        priority=Priority.ROUTINE,
        terms=("bill", "payment", "invoice", "charges", "paisa", "refund"),
    ),
)

_HINDI_HINTS = (
    "nahi", "nhi", "hai", "kab", "kya", "chahiye", "kar", "mujhe", "mera",
    "bahut", "bohot", "thoda", "please bhej", "de do", "aap",
)

_SCRIPT_RANGES: tuple[tuple[str, int, int], ...] = (
    (Language.HINDI.value, 0x0900, 0x097F),
    (Language.BENGALI.value, 0x0980, 0x09FF),
    (Language.TAMIL.value, 0x0B80, 0x0BFF),
)

_PAIN_SCALE_RE = re.compile(r"\b(?:pain|dard)\D{0,15}(\d{1,2})\b")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower().strip()
    return re.sub(r"\s+", " ", text)


def detect_language(text: str) -> Language:
    for lang, start, end in _SCRIPT_RANGES:
        if any(start <= ord(ch) <= end for ch in text):
            return Language(lang)
    lowered = normalize(text)
    if any(re.search(rf"\b{re.escape(hint)}", lowered) for hint in _HINDI_HINTS):
        return Language.HINGLISH
    return Language.ENGLISH


def extract_pain_score(text: str) -> int | None:
    match = _PAIN_SCALE_RE.search(normalize(text))
    if not match:
        return None
    score = int(match.group(1))
    return score if 0 <= score <= 10 else None


def classify(text: str) -> Classification:
    """Classify a free-text patient message into a routable request."""
    lowered = normalize(text)
    language = detect_language(text)

    best: tuple[float, IntentRule, list[str]] | None = None
    for rule in RULES:
        matched = [term for term in rule.terms if term in lowered]
        if not matched:
            continue
        score = rule.weight * (1 + 0.25 * (len(matched) - 1))
        if best is None or score > best[0]:
            best = (score, rule, matched)

    if best is None:
        return Classification(
            intent="unclassified",
            track=Track.INFORMATION,
            department=Department.FRONT_DESK,
            priority=Priority.ROUTINE,
            language=language,
            confidence=0.2,
            matched_terms=[],
        )

    score, rule, matched = best
    priority = rule.priority
    # A stated high pain score upgrades a routine symptom report.
    pain = extract_pain_score(lowered)
    if pain is not None and pain >= 7 and rule.track is Track.CLINICAL:
        priority = Priority.CRITICAL

    confidence = min(0.99, 0.55 + 0.15 * score)
    return Classification(
        intent=rule.intent,
        track=rule.track,
        department=rule.department,
        priority=priority,
        language=language,
        confidence=round(confidence, 2),
        matched_terms=matched,
        auto_answerable=rule.auto_answerable,
    )
