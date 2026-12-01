"""Linq360 domain enums for dashboard tables."""
from __future__ import annotations

from enum import Enum


class AppointmentType(str, Enum):
    REQUEST = "REQUEST"
    BOOKING = "BOOKING"
    CALL = "CALL"
    WALK_IN = "WALK_IN"


class ConsultationType(str, Enum):

    IN_PERSON = "in-person"
    TELECONSULTATION = "teleconsultation"


class PatientQueueStatus(str, Enum):
    """Queue status on a ``todays_schedule`` item (Nest ``PatientQueueStatus``)."""

    REQUESTED = "REQUESTED"
    SCHEDULED = "SCHEDULED"
    BLOCKED = "BLOCKED"
    CHECK_IN = "CHECK_IN"
    START_CONSULTATION = "START_CONSULTATION"
    PAUSED = "PAUSE"
    COMPLETED = "COMPLETED"
    WALK_IN = "WALK_IN"
    TELECONSULTATION = "TELECONSULTATION"
    RESCHEDULE = "RESCHEDULE"
    NO_SHOW = "NO_SHOW"
    CANCELLED = "CANCELLED"
