import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query

from app.api.deps import CurrentUser, SessionDep, get_current_active_superuser
from app.api.device_errors import (
    device_error_responses,
    raise_device_lifecycle_error,
)
from app.device_lifecycle.commands import (
    adjust_deletion_retention,
    batch_restore_devices,
    correct_deletion_reason,
    restore_device,
)
from app.device_lifecycle.errors import DeviceLifecycleError
from app.device_lifecycle.models import DeviceDeletionReason
from app.device_lifecycle.queries import RecycleBinEntry, list_recycle_bin
from app.device_lifecycle.schemas import (
    BatchOperationResult,
    BatchRestoreRequest,
    DeviceDeletionCommandResult,
    DeviceDeletionCyclePublic,
    DeviceDeletionReasonCorrectionRequest,
    DeviceRestoreRequest,
    DeviceRetentionUpdateRequest,
    RecycleBinItemPublic,
    RecycleBinPublic,
    to_deletion_cycle_public,
)
from app.models import DevicePublic

router = APIRouter(prefix="/device-recycle-bin", tags=["device-recycle-bin"])


def _to_recycle_item(entry: RecycleBinEntry) -> RecycleBinItemPublic:
    return RecycleBinItemPublic(
        device=DevicePublic.model_validate(entry.device),
        deletion_cycle=to_deletion_cycle_public(
            DeviceDeletionCommandResult(
                device=entry.device,
                deletion_cycle=entry.deletion_cycle,
            )
        ),
    )


@router.get(
    "/",
    response_model=RecycleBinPublic,
    dependencies=[Depends(get_current_active_superuser)],
    responses=device_error_responses(),
)
def read_recycle_bin(
    session: SessionDep,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
    device_code: str | None = Query(default=None, max_length=64),
    reason_code: DeviceDeletionReason | None = None,
) -> Any:
    entries, count = list_recycle_bin(
        session=session,
        skip=skip,
        limit=limit,
        device_code=device_code,
        reason_code=reason_code,
    )
    return RecycleBinPublic(
        data=[_to_recycle_item(entry) for entry in entries],
        count=count,
    )


@router.post(
    "/batch-restores",
    response_model=BatchOperationResult,
    dependencies=[Depends(get_current_active_superuser)],
    responses=device_error_responses(),
)
def batch_restore_recycled_devices(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    batch_in: BatchRestoreRequest,
) -> Any:
    return batch_restore_devices(
        session=session,
        actor=current_user,
        request=batch_in,
    )


@router.post(
    "/{device_id}/restore",
    response_model=DevicePublic,
    dependencies=[Depends(get_current_active_superuser)],
    responses=device_error_responses(not_found=True, conflict=True),
)
def restore_recycled_device(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    device_id: uuid.UUID,
    device_in: DeviceRestoreRequest,
) -> Any:
    try:
        device = restore_device(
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


@router.patch(
    "/{device_id}/retention",
    response_model=DeviceDeletionCyclePublic,
    dependencies=[Depends(get_current_active_superuser)],
    responses=device_error_responses(not_found=True, conflict=True, business_422=True),
)
def update_recycled_device_retention(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    device_id: uuid.UUID,
    device_in: DeviceRetentionUpdateRequest,
) -> Any:
    try:
        result = adjust_deletion_retention(
            session=session,
            device_id=device_id,
            actor=current_user,
            command=device_in,
        )
        session.commit()
        return to_deletion_cycle_public(result)
    except DeviceLifecycleError as exc:
        session.rollback()
        raise_device_lifecycle_error(exc)
    except Exception:
        session.rollback()
        raise


@router.post(
    "/{device_id}/reason-corrections",
    response_model=DeviceDeletionCyclePublic,
    dependencies=[Depends(get_current_active_superuser)],
    responses=device_error_responses(not_found=True, conflict=True, business_422=True),
)
def correct_recycled_device_reason(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    device_id: uuid.UUID,
    device_in: DeviceDeletionReasonCorrectionRequest,
) -> Any:
    try:
        result = correct_deletion_reason(
            session=session,
            device_id=device_id,
            actor=current_user,
            command=device_in,
        )
        session.commit()
        return to_deletion_cycle_public(result)
    except DeviceLifecycleError as exc:
        session.rollback()
        raise_device_lifecycle_error(exc)
    except Exception:
        session.rollback()
        raise
