"""Stub integration layer over the Hospital Information System (HIS/EHR).

V1 reads from an in-memory fixture. The `HISClient` interface is what a real
deployment replaces with HL7/FHIR or vendor API calls; nothing else in the
codebase talks to hospital data directly.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.core.models import Language, Patient

_PATIENTS: dict[str, Patient] = {
    "+919000000001": Patient(
        phone="+919000000001",
        name="Anita Sharma",
        room="304-A",
        ward="Cardiology",
        language=Language.ENGLISH,
        assigned_nurse="Nurse Priya",
        floor_manager="Floor Manager Rakesh",
        dietary_restrictions=["low sodium"],
    ),
    "+919000000002": Patient(
        phone="+919000000002",
        name="Ramesh Yadav",
        room="212-B",
        ward="Orthopaedics",
        language=Language.HINGLISH,
        assigned_nurse="Nurse Kavita",
        floor_manager="Floor Manager Rakesh",
        dietary_restrictions=["diabetic"],
    ),
    "+919000000003": Patient(
        phone="+919000000003",
        name="Meera Nair",
        room="Pre-Admission",
        ward="Day Care",
        language=Language.ENGLISH,
        assigned_nurse="Nurse Joseph",
        floor_manager="Floor Manager Sunita",
        admission_state="pre_admission",
    ),
}

_ROUNDS = {
    "Cardiology": "10:30",
    "Orthopaedics": "09:15",
    "Day Care": "11:00",
}


class HISClient:
    """Read-only façade over hospital systems."""

    def get_patient(self, phone: str) -> Patient | None:
        return _PATIENTS.get(phone)

    def upsert_patient(self, patient: Patient) -> Patient:
        _PATIENTS[patient.phone] = patient
        return patient

    def all_patients(self) -> list[Patient]:
        return list(_PATIENTS.values())

    def next_doctor_round(self, patient: Patient) -> str:
        """Answer schedule questions without involving clinical staff."""
        time_str = _ROUNDS.get(patient.ward, "11:00")
        hour, minute = (int(part) for part in time_str.split(":"))
        now = datetime.now(timezone.utc)
        target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if target < now:
            target += timedelta(days=1)
        return (
            f"Dr. rounds for {patient.ward} (room {patient.room}) are scheduled "
            f"at {time_str} IST. Timings can shift with clinical priorities; "
            f"we'll message you if they change."
        )


his_client = HISClient()
