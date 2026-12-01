"""Single source of truth for LinQ360 glance / appointment_json shapes (DRY).

No imports from ``services`` — keeps model/schema import graphs acyclic.
"""
from __future__ import annotations

from typing import Any

from .models.enums import AppointmentType, PatientQueueStatus

TODAYS_SCHEDULE_KEY = "todays_schedule"
GLANCE_CONTENT_KEY = "content"
GLANCE_APPOINTMENTS_KEY = "appointments"
GLANCE_REQUESTS_KEY = "requests"
GLANCE_PAYMENTS_KEY = "payments"

# Higher rank must not be overwritten by a lower Nest snapshot status.
_QUEUE_STATUS_RANK: dict[str, int] = {
    PatientQueueStatus.REQUESTED.value: 0,
    PatientQueueStatus.SCHEDULED.value: 1,
    PatientQueueStatus.WALK_IN.value: 1,
    PatientQueueStatus.TELECONSULTATION.value: 1,
    PatientQueueStatus.RESCHEDULE.value: 1,
    PatientQueueStatus.BLOCKED.value: 2,
    PatientQueueStatus.CHECK_IN.value: 3,
    PatientQueueStatus.START_CONSULTATION.value: 4,
    PatientQueueStatus.PAUSED.value: 5,
    PatientQueueStatus.COMPLETED.value: 6,
    PatientQueueStatus.CANCELLED.value: 7,
    PatientQueueStatus.NO_SHOW.value: 7,
}

_ACTIVE_APPOINTMENT_STATUSES = frozenset(
    {
        PatientQueueStatus.SCHEDULED.value,
        PatientQueueStatus.BLOCKED.value,
        PatientQueueStatus.CHECK_IN.value,
        PatientQueueStatus.START_CONSULTATION.value,
        PatientQueueStatus.PAUSED.value,
        PatientQueueStatus.WALK_IN.value,
        PatientQueueStatus.TELECONSULTATION.value,
        PatientQueueStatus.RESCHEDULE.value,
    }
)

GLANCE_RESPONSE_KEYS = (
    GLANCE_CONTENT_KEY,
    GLANCE_APPOINTMENTS_KEY,
    GLANCE_REQUESTS_KEY,
    GLANCE_PAYMENTS_KEY,
    TODAYS_SCHEDULE_KEY,
)


def empty_todays_schedule() -> dict[str, list[Any]]:
    """Empty stored ``appointment_json`` document."""
    return {TODAYS_SCHEDULE_KEY: []}


def normalize_todays_schedule(appointment_json: object) -> dict[str, list[Any]]:
    """Normalize stored JSON to ``{ "todays_schedule": [ ... ] }``.

    Accepts:
    - already-wrapped ``{ todays_schedule: [...] }``
    - bare list of patients
    - legacy flat single patient object
    - null / empty → empty schedule
    """
    if appointment_json is None:
        return empty_todays_schedule()

    if isinstance(appointment_json, list):
        return {
            TODAYS_SCHEDULE_KEY: [
                item for item in appointment_json if isinstance(item, dict)
            ]
        }

    if not isinstance(appointment_json, dict):
        return empty_todays_schedule()

    schedule = appointment_json.get(TODAYS_SCHEDULE_KEY)
    if isinstance(schedule, list):
        return {
            TODAYS_SCHEDULE_KEY: [item for item in schedule if isinstance(item, dict)]
        }

    if appointment_json.get("patient_meta_code") is not None:
        return {TODAYS_SCHEDULE_KEY: [dict(appointment_json)]}

    return empty_todays_schedule()


def schedule_items(appointment_json: object) -> list[dict[str, Any]]:
    """Patient list only (for glance ``todays_schedule``)."""
    return list(normalize_todays_schedule(appointment_json)[TODAYS_SCHEDULE_KEY])


def _queue_status_str(item: dict[str, Any]) -> str:
    raw = item.get("patient_queue_status")
    if raw is None:
        return ""
    text = str(raw).strip()
    return text


def _queue_status_rank(status: str) -> int:
    if not status:
        return -1
    return _QUEUE_STATUS_RANK.get(status, -1)


def merge_todays_schedule(
    existing: list[dict[str, Any]] | None,
    incoming: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Merge Nest snapshot onto stored schedule without demoting queue status.

    Nest's list is the authority for which appointments exist. For matching
    ``appointment_id``, a lower-progress Nest ``patient_queue_status`` does not
    overwrite a higher stored status.
    """
    by_id: dict[str, dict[str, Any]] = {}
    for item in existing or []:
        if not isinstance(item, dict):
            continue
        aid = item.get("appointment_id")
        if aid is None or str(aid).strip() == "":
            continue
        by_id[str(aid)] = item

    merged: list[dict[str, Any]] = []
    for item in incoming or []:
        if not isinstance(item, dict):
            continue
        row = dict(item)
        aid = row.get("appointment_id")
        if aid is not None and str(aid).strip() != "":
            prev = by_id.get(str(aid))
            if prev is not None:
                prev_status = _queue_status_str(prev)
                new_status = _queue_status_str(row)
                if prev_status and (
                    not new_status
                    or _queue_status_rank(new_status) < _queue_status_rank(prev_status)
                ):
                    row["patient_queue_status"] = prev_status
        merged.append(row)
    return merged


def counts_from_schedule(
    schedule: list[dict[str, Any]] | None,
) -> tuple[int, int]:
    """Return ``(appointments, requests)`` derived from ``patient_queue_status``."""
    appointments = 0
    requests = 0
    for item in schedule or []:
        if not isinstance(item, dict):
            continue
        status = _queue_status_str(item)
        if not status:
            appt_type = str(item.get("appointment_type") or "").strip()
            if appt_type == AppointmentType.REQUEST.value:
                requests += 1
            elif appt_type in {
                AppointmentType.BOOKING.value,
                AppointmentType.CALL.value,
                AppointmentType.WALK_IN.value,
            }:
                appointments += 1
            continue
        if status == PatientQueueStatus.REQUESTED.value:
            requests += 1
        elif status in _ACTIVE_APPOINTMENT_STATUSES:
            appointments += 1
    return appointments, requests


def as_count(value: object, *, fallback: int = 0) -> int:
    """Coerce stored JSON/int count to a non-negative int for the glance API."""
    if value is None:
        return fallback if fallback >= 0 else 0
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value if value >= 0 else 0
    if isinstance(value, float):
        number = int(value)
        return number if number >= 0 else 0
    if isinstance(value, dict):
        if "count" in value:
            return as_count(value.get("count"), fallback=fallback)
        if not value:
            return fallback if fallback >= 0 else 0
    return fallback if fallback >= 0 else 0


def count_document(value: object) -> dict[str, int]:
    """Store badge counts as ``{"count": N}`` for JSON columns (DRY with ``as_count``)."""
    return {"count": as_count(value, fallback=0)}


def content_glance_response(content: dict[str, Any]) -> dict[str, Any]:
    """Content-only glance document (identity token paths)."""
    return {
        GLANCE_CONTENT_KEY: content,
        GLANCE_PAYMENTS_KEY: {},
    }


def appointments_glance_response(
    *,
    requests: object = None,
    appointments: object = None,
    appointment_json: object = None,
) -> dict[str, Any]:
    """Appointments-only glance document (select token / webhook paths)."""
    schedule = schedule_items(appointment_json)
    return {
        GLANCE_APPOINTMENTS_KEY: as_count(appointments, fallback=len(schedule)),
        GLANCE_REQUESTS_KEY: as_count(requests, fallback=0),
        TODAYS_SCHEDULE_KEY: schedule,
    }


def merge_glance_response(
    content: dict[str, Any],
    *,
    requests: object = None,
    appointments: object = None,
    appointment_json: object = None,
) -> dict[str, Any]:
    """Merged glance document (legacy / WS when both sections needed)."""
    return {
        **content_glance_response(content),
        **appointments_glance_response(
            requests=requests,
            appointments=appointments,
            appointment_json=appointment_json,
        ),
    }


def workspace_id_or_zero(workspace_id: int | None) -> int:
    return int(workspace_id) if workspace_id is not None else 0
