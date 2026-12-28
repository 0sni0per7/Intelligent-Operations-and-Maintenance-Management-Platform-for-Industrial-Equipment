import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.api.deps import CurrentUser, SessionDep
from app.device_history.queries import (
    DeviceHistoryForbidden,
    DeviceHistoryIntegrityError,
    DeviceHistoryNotFound,
    DeviceHistoryQueryError,
    get_device_history_detail,
    list_device_history,
    require_history_device,
)
from app.device_history.schemas import (
    DeviceHistoryDetailPublic,
    DeviceHistoryListPublic,
)

router = APIRouter(prefix="/devices", tags=["device-history"])


@router.get(
    "/{device_id}/history",
    response_model=DeviceHistoryListPublic,
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "History access is not permitted"},
        404: {"description": "Device history not found"},
    },
)
def read_device_history(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    device_id: uuid.UUID,
    cursor: str | None = Query(default=None, max_length=2048),
    limit: int = Query(default=50, ge=1, le=100),
    occurred_from: datetime | None = None,
    occurred_to: datetime | None = None,
    changed_field: str | None = Query(default=None, max_length=128),
) -> Any:
    try:
        require_history_device(
            session=session,
            device_id=device_id,
            current_user=current_user,
        )
        return list_device_history(
            session=session,
            device_id=device_id,
            limit=limit,
            cursor_token=cursor,
            occurred_from=occurred_from,
            occurred_to=occurred_to,
            changed_field=changed_field,
        )
    except DeviceHistoryNotFound as exc:
        raise HTTPException(status_code=404, detail="Device history not found") from exc
    except DeviceHistoryForbidden as exc:
        raise HTTPException(
            status_code=403,
            detail="Superuser access required for recycled device history",
        ) from exc
    except DeviceHistoryQueryError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get(
    "/{device_id}/history/{entry_id}",
    response_model=DeviceHistoryDetailPublic,
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "History access is not permitted"},
        404: {"description": "Device history entry not found"},
        500: {"description": "Device history snapshot integrity error"},
    },
)
def read_device_history_detail(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    device_id: uuid.UUID,
    entry_id: uuid.UUID,
) -> Any:
    try:
        require_history_device(
            session=session,
            device_id=device_id,
            current_user=current_user,
        )
        return get_device_history_detail(
            session=session,
            device_id=device_id,
            entry_id=entry_id,
        )
    except DeviceHistoryNotFound as exc:
        raise HTTPException(
            status_code=404, detail="Device history entry not found"
        ) from exc
    except DeviceHistoryForbidden as exc:
        raise HTTPException(
            status_code=403,
            detail="Superuser access required for recycled device history",
        ) from exc
    except DeviceHistoryIntegrityError as exc:
        raise HTTPException(
            status_code=500,
            detail={
                "code": "HISTORY_SNAPSHOT_INTEGRITY_ERROR",
                "message": "Device history snapshot integrity check failed",
            },
        ) from exc
