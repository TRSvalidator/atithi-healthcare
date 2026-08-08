"""LLM-backed intent classification with the rule engine as a safety net.

The rule engine always runs first. The LLM is consulted only when rules are
unsure (low confidence or no match), and its answer is rejected whenever it
would *downgrade* a priority the rules considered clinically urgent — so a
model failure can never hide an emergency.
"""

from __future__ import annotations

import json
import logging
import os

from app.core.intents import classify as rule_classify
from app.core.models import Classification, Department, Language, Priority, Track

logger = logging.getLogger(__name__)

#: Below this, the rule engine is treated as a guess worth a second opinion.
LOW_CONFIDENCE = 0.7

_PRIORITY_RANK = {
    Priority.INFORMATIONAL: 0,
    Priority.ROUTINE: 1,
    Priority.URGENT: 2,
    Priority.CRITICAL: 3,
}

_TRACKS = [t.value for t in Track]
_DEPARTMENTS = [d.value for d in Department]
_PRIORITIES = [p.value for p in Priority]
_LANGUAGES = [lang.value for lang in Language]

_SYSTEM_PROMPT = f"""You classify messages sent by hospital patients over WhatsApp.
Reply with JSON only, matching this schema:
{{"intent": str, "track": one of {_TRACKS}, "department": one of {_DEPARTMENTS},
 "priority": one of {_PRIORITIES}, "language": one of {_LANGUAGES}, "confidence": float 0-1}}
Rules:
- Anything suggesting a medical emergency (breathing difficulty, chest pain,
  bleeding, unconsciousness) is priority "critical", track "clinical",
  department "rapid_response".
- Device alarms and symptom reports are "urgent" and go to "nursing".
- Comfort/amenity requests are "routine" (housekeeping, dietary, maintenance).
- Questions about schedules, reports or visiting hours are "informational" and
  go to "ai_assistant".
- Never give medical advice. Never invent a department outside the list.
"""


def _model() -> str:
    return os.environ.get("ATITHI_LLM_MODEL", "gpt-4o-mini")


def enabled() -> bool:
    return bool(os.environ.get("OPENAI_API_KEY")) and os.environ.get(
        "ATITHI_LLM_CLASSIFIER", "1"
    ) == "1"


def _call_llm(message: str) -> dict | None:
    from openai import OpenAI

    client = OpenAI()
    response = client.chat.completions.create(
        model=_model(),
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": message},
        ],
    )
    content = response.choices[0].message.content
    return json.loads(content) if content else None


def _parse(payload: dict, fallback: Classification) -> Classification:
    return Classification(
        intent=str(payload.get("intent") or fallback.intent),
        track=Track(payload["track"]),
        department=Department(payload["department"]),
        priority=Priority(payload["priority"]),
        language=Language(payload.get("language", fallback.language.value)),
        confidence=float(payload.get("confidence", 0.75)),
        matched_terms=fallback.matched_terms,
        auto_answerable=Department(payload["department"]) is Department.AI_ASSISTANT,
    )


def classify(message: str) -> Classification:
    """Classify a patient message, preferring rules and escalating ties upward."""
    rules = rule_classify(message)
    if not enabled() or rules.confidence >= LOW_CONFIDENCE:
        return rules

    try:
        payload = _call_llm(message)
        if not payload:
            return rules
        llm = _parse(payload, rules)
    except Exception:  # noqa: BLE001 - the rule engine is always a valid answer
        logger.exception("LLM classification failed; falling back to rules")
        return rules

    # Safety net: never let the model calm down a request the rules flagged.
    if _PRIORITY_RANK[llm.priority] < _PRIORITY_RANK[rules.priority] and rules.matched_terms:
        return rules
    llm.matched_terms = rules.matched_terms
    return llm
