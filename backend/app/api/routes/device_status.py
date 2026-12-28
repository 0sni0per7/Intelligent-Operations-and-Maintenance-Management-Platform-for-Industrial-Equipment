import uuid
from typing import Any

from fastapi import APIRouter, Depends

from app.api.deps import CurrentUser, SessionDep, get_current_active_superuser
from app.api.device_errors import (
    device_error_responses,
    raise_device_lifecycle_error,
)
from app.device_lifecycle.commands import transition_device_status
from app.device_lifecycle.errors import DeviceLifecycleError
from app.device_lifecycle.schemas import DeviceStatusTransitionRequest
from app.models import DevicePublic

router = APIRouter(prefix="/devices", tags=["devices"])


@router.post(
    "/{device_id}/status-transitions",
    response_model=DevicePublic,
    dependencies=[Depends(get_current_active_superuser)],
    responses=device_error_responses(
        not_found=True,
        conflict=True,
        business_422=True,
    ),
)
def transition_status(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    device_id: uuid.UUID,
    device_in: DeviceStatusTransitionRequest,
) -> Any:
    try:
        device = transition_device_status(
            session=session,
            device_id=device_id,
            actor=current_user,
            command=device_in,
        )
        session.commit()
        return DevicePublic.model_validate(device)
    except DeviceLifecycleError as exc:
        session.rollback()
        raise_device_lifecycle_error(exc)
    except Exception:
        session.rollback()
        raise
