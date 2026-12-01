"""Pydantic shapes for workspace doctor dashboard appointment JSON."""
from __future__ import annotations

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator

from ..glance_shapes import TODAYS_SCHEDULE_KEY, empty_todays_schedule
from ..models.enums import AppointmentType, ConsultationType, PatientQueueStatus


class WorkspaceAppointmentItem(BaseModel):
    """One patient appointment inside ``appointment_json.todays_schedule``."""

    model_config = ConfigDict(use_enum_values=True, populate_by_name=True)

    appointment_id: str | None = Field(
        default=None,
        max_length=255,
        validation_alias=AliasChoices("appointment_id", "appointmentId"),
    )
    patient_meta_code: str = Field(..., max_length=255)
    appointment_type: AppointmentType
    patient_name: str = Field(..., max_length=255)
    first_name: str = Field(..., max_length=255)
    last_name: str = Field(..., max_length=255)
    consultation_type: ConsultationType
    consultation_name: str | None = Field(
        default=None,
        max_length=255,
        validation_alias=AliasChoices("consultation_name", "consultationName"),
    )
    time_slot: str = Field(..., max_length=255)
    patient_queue_status: PatientQueueStatus | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "patient_queue_status",
            "patien_queue_status",
        ),
    )

    @field_validator("appointment_id", mode="before")
    @classmethod
    def _coerce_appointment_id(cls, value: object) -> str | None:
        if value is None or value == "":
            return None
        return str(value)


class AppointmentJsonDocument(BaseModel):
    """Stored ``appointment_json`` / glance ``appointments`` shape (DRY with service)."""

    todays_schedule: list[WorkspaceAppointmentItem] = Field(
        default_factory=list,
        description=f"Patient list under key ``{TODAYS_SCHEDULE_KEY}``",
    )

    @classmethod
    def empty(cls) -> AppointmentJsonDocument:
        return cls.model_validate(empty_todays_schedule())

