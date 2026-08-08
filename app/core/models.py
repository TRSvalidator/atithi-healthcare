"""Domain models for the Atithi OS routing backend."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum

from pydantic import BaseModel, Field


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Track(str, Enum):
    """Operational tracks described in the V1 product report."""

    HOSPITALITY = "hospitality"
    CLINICAL = "clinical"
    PRE_ADMISSION = "pre_admission"
    POST_DISCHARGE = "post_discharge"
    INFORMATION = "information"


class Department(str, Enum):
    HOUSEKEEPING = "housekeeping"
    DIETARY = "dietary"
    MAINTENANCE = "maintenance"
    NURSING = "nursing"
    RAPID_RESPONSE = "rapid_response"
    FRONT_DESK = "front_desk"
    TELEHEALTH = "telehealth"
    AI_ASSISTANT = "ai_assistant"


class Priority(str, Enum):
    CRITICAL = "critical"
    URGENT = "urgent"
    ROUTINE = "routine"
    INFORMATIONAL = "informational"


#: Acknowledgement SLA per priority, in seconds. Breaching auto-escalates.
SLA_SECONDS: dict[Priority, int] = {
    Priority.CRITICAL: 60,
    Priority.URGENT: 300,
    Priority.ROUTINE: 1800,
    Priority.INFORMATIONAL: 3600,
}


class TicketStatus(str, Enum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"
    ESCALATED = "escalated"
    AUTO_ANSWERED = "auto_answered"


class Language(str, Enum):
    ENGLISH = "en"
    HINDI = "hi"
    HINGLISH = "hi-en"
    BENGALI = "bn"
    TAMIL = "ta"


class Patient(BaseModel):
    phone: str
    name: str
    room: str
    ward: str
    language: Language = Language.ENGLISH
    assigned_nurse: str
    floor_manager: str
    dietary_restrictions: list[str] = Field(default_factory=list)
    admission_state: str = "admitted"  # pre_admission | admitted | discharged


class Classification(BaseModel):
    """Output of the intent parsing engine."""

    intent: str
    track: Track
    department: Department
    priority: Priority
    language: Language
    confidence: float
    matched_terms: list[str] = Field(default_factory=list)
    auto_answerable: bool = False


class Ticket(BaseModel):
    id: str
    patient_phone: str
    patient_name: str
    room: str
    ward: str
    message: str
    intent: str
    track: Track
    department: Department
    priority: Priority
    language: Language
    status: TicketStatus = TicketStatus.OPEN
    assignee: str
    reply: str
    created_at: datetime = Field(default_factory=utcnow)
    acknowledged_at: datetime | None = None
    resolved_at: datetime | None = None
    escalated_at: datetime | None = None
    escalated_to: str | None = None
    notes: list[str] = Field(default_factory=list)

    @property
    def sla_seconds(self) -> int:
        return SLA_SECONDS[self.priority]

    def sla_deadline_breached(self, now: datetime | None = None) -> bool:
        if self.status is not TicketStatus.OPEN:
            return False
        now = now or utcnow()
        return (now - self.created_at).total_seconds() >= self.sla_seconds
