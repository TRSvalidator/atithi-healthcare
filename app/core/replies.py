"""Patient-facing reply composition.

Tone rules from the V1 report: calm, reassuring, never gives medical advice,
acknowledges distress and confirms that help is on the way.
"""

from __future__ import annotations

from app.core.models import Classification, Language, Patient, Priority

_TEMPLATES: dict[str, dict[Language, str]] = {
    "medical_emergency": {
        Language.ENGLISH: (
            "We've alerted the rapid response team for room {room} right now. "
            "Please stay as still as you can — help is on the way."
        ),
        Language.HINGLISH: (
            "Room {room} ke liye rapid response team ko abhi alert kar diya "
            "hai. Aaram se rahiye, madad aa rahi hai."
        ),
    },
    "device_alarm": {
        Language.ENGLISH: (
            "Thank you for telling us. {nurse} has been paged for room {room} "
            "and will attend to the device shortly."
        ),
        Language.HINGLISH: (
            "Batane ke liye dhanyavaad. {nurse} ko room {room} ke liye page "
            "kar diya gaya hai, wo jaldi pahunchenge."
        ),
    },
    "clinical_symptom": {
        Language.ENGLISH: (
            "I'm sorry you're feeling this way. {nurse} has been notified for "
            "room {room} and will check on you. I can't advise on treatment, "
            "but your nurse will."
        ),
        Language.HINGLISH: (
            "Aapki taqleef ke liye khed hai. {nurse} ko room {room} ke liye "
            "soochit kar diya hai, wo aapko dekhne aayenge."
        ),
    },
    "doctor_schedule": {
        Language.ENGLISH: "{answer}",
        Language.HINGLISH: "{answer}",
    },
    "food_request": {
        Language.ENGLISH: (
            "Noted for room {room} — the dietary team has your request.{diet}"
        ),
        Language.HINGLISH: (
            "Room {room} ke liye note kar liya — dietary team ko bhej diya "
            "hai.{diet}"
        ),
    },
    "housekeeping_request": {
        Language.ENGLISH: (
            "Certainly — housekeeping has been notified for room {room}. "
            "You'll get a confirmation once it's delivered."
        ),
        Language.HINGLISH: (
            "Bilkul — housekeeping ko room {room} ke liye bata diya hai. "
            "Pahunchte hi confirmation mil jayega."
        ),
    },
    "maintenance_request": {
        Language.ENGLISH: (
            "Sorry about that. Maintenance has been dispatched to room {room}."
        ),
        Language.HINGLISH: (
            "Iske liye khed hai. Maintenance ko room {room} bhej diya hai."
        ),
    },
    "pre_admission": {
        Language.ENGLISH: (
            "Happy to help with your admission. The front desk has your "
            "request and will share the checklist and directions on WhatsApp."
        ),
        Language.HINGLISH: (
            "Admission mein madad ke liye front desk ko bata diya hai — "
            "checklist aur directions WhatsApp par bhej denge."
        ),
    },
    "post_discharge_followup": {
        Language.ENGLISH: (
            "Thank you for the update. Your care team will review this and "
            "reach out if anything needs attention."
        ),
        Language.HINGLISH: (
            "Update ke liye dhanyavaad. Aapki care team isse dekhegi aur "
            "zaroorat hone par sampark karegi."
        ),
    },
    "billing_query": {
        Language.ENGLISH: (
            "The front desk has your billing query for room {room} and will "
            "respond here shortly."
        ),
        Language.HINGLISH: (
            "Room {room} ki billing query front desk ko bhej di hai, jawaab "
            "yahin milega."
        ),
    },
    "unclassified": {
        Language.ENGLISH: (
            "Thanks for reaching out. I've passed this to the front desk for "
            "room {room} so a person can help you directly."
        ),
        Language.HINGLISH: (
            "Sampark karne ke liye dhanyavaad. Room {room} ke liye front desk "
            "ko bhej diya hai, wo seedha madad karenge."
        ),
    },
}

_ESCALATION_NOTICE = {
    Language.ENGLISH: (
        "We haven't confirmed your request yet, so it has been escalated to "
        "{manager}. Someone will reach you shortly."
    ),
    Language.HINGLISH: (
        "Aapki request abhi confirm nahi hui, isliye ise {manager} tak "
        "escalate kar diya hai. Koi jaldi sampark karega."
    ),
}


def _for_language(mapping: dict[Language, str], language: Language) -> str:
    if language in mapping:
        return mapping[language]
    if language is not Language.ENGLISH and Language.HINGLISH in mapping:
        return mapping[Language.HINGLISH]
    return mapping[Language.ENGLISH]


def compose_reply(
    classification: Classification,
    patient: Patient,
    auto_answer: str | None = None,
) -> str:
    template = _for_language(
        _TEMPLATES.get(classification.intent, _TEMPLATES["unclassified"]),
        classification.language,
    )
    diet = ""
    if classification.intent == "food_request" and patient.dietary_restrictions:
        diet = (
            " Your chart notes: "
            + ", ".join(patient.dietary_restrictions)
            + " — the kitchen will honour these."
        )
    reply = template.format(
        room=patient.room,
        nurse=patient.assigned_nurse,
        answer=auto_answer or "",
        diet=diet,
    )
    if classification.priority is Priority.CRITICAL:
        reply += (
            " Please do not wait for a reply if things worsen — press the "
            "emergency call button."
        )
    return reply.strip()


def compose_escalation_notice(patient: Patient) -> str:
    return _for_language(_ESCALATION_NOTICE, patient.language).format(
        manager=patient.floor_manager
    )
