"""Dashboard HTTP handlers (glance, webhook, content engagement).

Routes are registered in ``dashboard.config.routing``.
"""
from __future__ import annotations

import logging
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, WebSocket, WebSocketDisconnect, status

from ...core.config import Settings, get_settings
from ...core.exceptions import ForbiddenError, UnauthorizedError
from ...core.rbac import get_current_user
from ...db.session import DbSession
from ...models.enums import UserRole
from ...repositories.doctor_repository import DoctorRepository
from ...repositories.linqmd_credentials_repository import LinqmdCredentialsRepository
from ..common.base_controller import BaseController
from ..config.auth import (
    WorkspaceIdentityAuth,
    WorkspaceSelectAuth,
    require_dashboard_webhook_auth,
    require_identity_auth,
    require_workspace_select_auth,
)
from ..services.practice_hub_pending_client import (
    PracticeHubPendingError,
    workspace_identity_from_token,
)
from .config.dashboard_service import DashboardService, GlanceDashboardMissing
from .dashboard_fields import (
    AppointmentsGlanceApiResponse,
    ContentEngagementResponse,
    ContentGlanceApiResponse,
    DashboardWebhookPayload,
    QueueStatusWebhookPayload,
)
from .dashboard_response import DashboardResponse
from .realtime.ws_hub import get_dashboard_ws_hub

logger = logging.getLogger(__name__)

_MSG_CONTENT_GET = "Glance content retrieved successfully"
_MSG_APPOINTMENTS_GET = "Glance appointments retrieved successfully"
_MSG_GLANCE_SYNC = "Glance synced successfully"
_MSG_DASHBOARD_WEBHOOK = "Dashboard webhook processed successfully"
_MSG_QUEUE_STATUS_WEBHOOK = "Patient queue status updated successfully"


class DashboardController(BaseController):
    """Thin HTTP adapter over DashboardService."""

    def __init__(self) -> None:
        self.dashboard_response = DashboardResponse()


_controller = DashboardController()


async def require_doctor_engagement_access(
    doctor_id: int,
    request: Request,
    db: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> int:
    """Caepy JWT via get_current_user, else LinQ360 identity → own doctor."""
    doctor = await DoctorRepository(db).get_by_id(doctor_id)
    if doctor is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor not found")

    try:
        user = await get_current_user(request, settings, db)
    except ForbiddenError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=exc.message,
        ) from exc
    except UnauthorizedError:
        user = None

    if user is not None:
        privileged = {
            UserRole.ADMIN.value,
            UserRole.OPERATION.value,
            UserRole.CONTENT_CREATOR.value,
        }
        if user.role in privileged:
            return doctor_id
        if user.doctor_id is not None and int(user.doctor_id) == doctor_id:
            return doctor_id
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not allowed to view this doctor's content engagement",
        )

    try:
        identity = await require_identity_auth(
            db, request.headers.get("Authorization")
        )
    except HTTPException:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=(
                "Authentication required. Pass Caepy JWT or "
                "Authorization: Bearer <identity_access_token>"
            ),
        ) from None

    creds = await LinqmdCredentialsRepository(db).get_by_linqmd_user_id(
        identity.linqmd_user_id
    )
    if creds is not None and int(creds.doctor_id) == doctor_id:
        return doctor_id
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Not allowed to view this doctor's content engagement",
    )


async def get_content_engagement(
    doctor_id: Annotated[int, Depends(require_doctor_engagement_access)],
    db: DbSession,
) -> ContentEngagementResponse:
    data = await DashboardService(db).get_engagement(doctor_id)
    return ContentEngagementResponse.model_validate(data)


async def get_glance_content(
    db: DbSession,
    auth: Annotated[WorkspaceIdentityAuth, Depends(require_identity_auth)],
) -> ContentGlanceApiResponse:
    """Content panel: identity token only (no appointments)."""

    async def _run(_: Any = None) -> dict[str, Any]:
        return await DashboardService(db).get_content_glance(auth.linqmd_user_id)

    envelope = await _controller.execute_method(
        _run, None, success_msg=_MSG_CONTENT_GET, pass_payload=True
    )
    if envelope.get("status_code") != 200:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=envelope.get("msg") or "Glance content failed",
        )
    return _controller.dashboard_response.content_success(
        _MSG_CONTENT_GET, envelope["data"]
    )


async def get_glance_appointments(
    db: DbSession,
    auth: Annotated[WorkspaceSelectAuth, Depends(require_workspace_select_auth)],
) -> AppointmentsGlanceApiResponse:
    """Appointments panel: workspace select token only."""
    if auth.workspace_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="workspace_access_token_main must include workspace_id",
        )

    async def _run(_: Any = None) -> dict[str, Any]:
        return await DashboardService(db).get_appointments_glance(
            auth.linqmd_user_id,
            workspace_id=int(auth.workspace_id),
            ws_user_id=auth.ws_user_id,
        )

    envelope = await _controller.execute_method(
        _run, None, success_msg=_MSG_APPOINTMENTS_GET, pass_payload=True
    )
    if envelope.get("status_code") != 200:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=envelope.get("msg") or "Glance appointments failed",
        )
    return _controller.dashboard_response.appointments_success(
        _MSG_APPOINTMENTS_GET, envelope["data"]
    )


async def sync_glance(
    db: DbSession,
    auth: Annotated[WorkspaceIdentityAuth, Depends(require_identity_auth)],
) -> ContentGlanceApiResponse:
    try:
        async def _run(_: Any = None) -> dict[str, Any]:
            data = await DashboardService(db).sync_pending_glance(auth.authorization)
            await db.commit()
            return data

        envelope = await _controller.execute_method(
            _run, None, success_msg=_MSG_GLANCE_SYNC, pass_payload=True
        )
    except GlanceDashboardMissing as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PracticeHubPendingError as exc:
        if exc.status_code == 401:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=str(exc),
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
    if envelope.get("status_code") != 200:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=envelope.get("msg") or "Glance sync failed",
        )
    return _controller.dashboard_response.content_success(
        _MSG_GLANCE_SYNC, envelope["data"]
    )


async def dashboard_webhook(
    payload: DashboardWebhookPayload,
    db: DbSession,
    _: Annotated[None, Depends(require_dashboard_webhook_auth)],
) -> AppointmentsGlanceApiResponse:
    """No Bearer — identity from body ``ph_user_id`` / ``ws_user_id`` / ``workspace_id``."""
    schedule = [
        item.model_dump(mode="json", exclude_none=True)
        for item in payload.todays_schedule
    ]
    try:
        async def _run(_: Any = None) -> dict[str, Any]:
            data = await DashboardService(db).process_dashboard_webhook(
                ph_user_id=int(payload.ph_user_id),
                ws_user_id=int(payload.ws_user_id),
                workspace_id=int(payload.workspace_id),
                event_type=payload.event_type,
                appointments=payload.appointments,
                requests=payload.requests,
                todays_schedule=schedule,
            )
            await db.commit()
            return data

        envelope = await _controller.execute_method(
            _run, None, success_msg=_MSG_DASHBOARD_WEBHOOK, pass_payload=True
        )
    except GlanceDashboardMissing as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PracticeHubPendingError as exc:
        if exc.status_code == 401:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=str(exc),
            ) from exc
        if exc.status_code == 400:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
    if envelope.get("status_code") != 200:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=envelope.get("msg") or "Dashboard webhook failed",
        )
    return _controller.dashboard_response.appointments_success(
        _MSG_DASHBOARD_WEBHOOK, envelope["data"]
    )


async def queue_status_webhook(
    payload: QueueStatusWebhookPayload,
    db: DbSession,
    _: Annotated[None, Depends(require_dashboard_webhook_auth)],
) -> AppointmentsGlanceApiResponse:
    """Patch ``patient_queue_status`` for one appointment_id (no Bearer)."""
    status_value = payload.patient_queue_status
    if hasattr(status_value, "value"):
        status_value = status_value.value

    try:
        async def _run(_: Any = None) -> dict[str, Any]:
            data = await DashboardService(db).upsert_patient_queue_status(
                ph_user_id=int(payload.ph_user_id),
                ws_user_id=int(payload.ws_user_id),
                workspace_id=int(payload.workspace_id),
                appointment_id=str(payload.appointment_id),
                patient_queue_status=str(status_value),
                consultation_name=payload.consultation_name,
            )
            await db.commit()
            return data

        envelope = await _controller.execute_method(
            _run, None, success_msg=_MSG_QUEUE_STATUS_WEBHOOK, pass_payload=True
        )
    except GlanceDashboardMissing as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PracticeHubPendingError as exc:
        if exc.status_code == 401:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=str(exc),
            ) from exc
        if exc.status_code == 404:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc
        if exc.status_code == 400:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
    if envelope.get("status_code") != 200:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=envelope.get("msg") or "Queue status webhook failed",
        )
    return _controller.dashboard_response.appointments_success(
        _MSG_QUEUE_STATUS_WEBHOOK, envelope["data"]
    )


async def dashboard_websocket(websocket: WebSocket, token: str = "") -> None:
    """Subscribe to ``dashboard:{workspace_id}:{ws_user_id}`` (select token query auth)."""
    if not token or not str(token).strip():
        await websocket.close(code=4401)
        return
    header = str(token).strip()
    if not header.lower().startswith("bearer "):
        header = f"Bearer {header}"
    try:
        identity = workspace_identity_from_token(
            header,
            require_ph_user_id=False,
            require_workspace_id=True,
        )
    except PracticeHubPendingError:
        await websocket.close(code=4401)
        return

    ws_user_id = identity.get("ws_user_id")
    workspace_id = identity.get("workspace_id")
    if ws_user_id is None or workspace_id is None:
        await websocket.close(code=4403)
        return

    hub = get_dashboard_ws_hub()
    room = await hub.connect(
        websocket,
        ws_user_id=int(ws_user_id),
        workspace_id=int(workspace_id),
    )
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        logger.info("dashboard_ws_disconnected room=%s", room)
    finally:
        hub.disconnect(websocket, room)
