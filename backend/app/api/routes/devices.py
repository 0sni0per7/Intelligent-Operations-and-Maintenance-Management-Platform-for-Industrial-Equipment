import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from app import crud
from app.api.deps import (
    CurrentUser,
    SessionDep,
    get_current_active_superuser,
)
from app.api.device_errors import (
    device_error_responses,
    raise_device_crud_error,
    raise_device_lifecycle_error,
)
from app.device_lifecycle.commands import (
    batch_soft_delete_devices,
    soft_delete_device,
)
from app.device_lifecycle.errors import DeviceLifecycleError
from app.device_lifecycle.schemas import (
    BatchDeleteRequest,
    BatchOperationResult,
    DeviceDeletionCyclePublic,
    DeviceSoftDeleteRequest,
    to_deletion_cycle_public,
)
from app.errors import DeviceCRUDError
from app.models import (
    DeviceCreate,
    DevicePublic,
    DevicesPublic,
    DeviceStatus,
    DeviceUpdate,
)

router = APIRouter(prefix="/devices", tags=["devices"])


@router.get(
    "/",
    response_model=DevicesPublic,
    responses=device_error_responses(),
)
def read_devices(
    session: SessionDep,
    _current_user: CurrentUser,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
    status: DeviceStatus | None = None,
    category_id: uuid.UUID | None = None,
    responsible_user_id: uuid.UUID | None = None,
    device_code: str | None = Query(default=None, max_length=64),
) -> Any:
    devices, count = crud.list_devices(
        session=session,
        skip=skip,
        limit=limit,
        status=status,
        category_id=category_id,
        responsible_user_id=responsible_user_id,
        device_code=device_code,
    )
    devices_public = [DevicePublic.model_validate(device) for device in devices]
    return DevicesPublic(data=devices_public, count=count)


@router.post(
    "/batch-deletions",
    response_model=BatchOperationResult,
    dependencies=[Depends(get_current_active_superuser)],
    responses=device_error_responses(business_422=True),
)
def batch_delete_devices(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    batch_in: BatchDeleteRequest,
) -> Any:
    return batch_soft_delete_devices(
        session=session,
        actor=current_user,
        request=batch_in,
    )


@router.get(
    "/{device_id}",
    response_model=DevicePublic,
    responses=device_error_responses(not_found=True),
)
def read_device(
    session: SessionDep,
    _current_user: CurrentUser,
    device_id: uuid.UUID,
) -> Any:
    device = crud.get_device(session=session, device_id=device_id)
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")
    return device


@router.post(
    "/",
    dependencies=[Depends(get_current_active_superuser)],
    response_model=DevicePublic,
    responses=device_error_responses(conflict=True, business_422=True),
)
def create_device(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    device_in: DeviceCreate,
) -> Any:
    try:
        return crud.create_device(
            session=session,
            device_in=device_in,
            actor=current_user,
        )
    except DeviceCRUDError as exc:
        raise_device_crud_error(exc)


@router.put(
    "/{device_id}",
    dependencies=[Depends(get_current_active_superuser)],
    response_model=DevicePublic,
    responses=device_error_responses(
        not_found=True,
        conflict=True,
        business_422=True,
    ),
)
def update_device(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    device_id: uuid.UUID,
    device_in: DeviceUpdate,
) -> Any:
    device = crud.get_device(session=session, device_id=device_id)
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")

    try:
        return crud.update_device(
            session=session,
            db_device=device,
            device_in=device_in,
            actor=current_user,
        )
    except DeviceLifecycleError as exc:
        session.rollback()
        raise_device_lifecycle_error(exc)
    except DeviceCRUDError as exc:
        raise_device_crud_error(exc)
    except Exception:
        session.rollback()
        raise


@router.delete(
    "/{device_id}",
    dependencies=[Depends(get_current_active_superuser)],
    response_model=DeviceDeletionCyclePublic,
    responses=device_error_responses(
        not_found=True,
        conflict=True,
        business_422=True,
    ),
)
def delete_device(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    device_id: uuid.UUID,
    device_in: DeviceSoftDeleteRequest,
) -> Any:
    try:
        result = soft_delete_device(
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
