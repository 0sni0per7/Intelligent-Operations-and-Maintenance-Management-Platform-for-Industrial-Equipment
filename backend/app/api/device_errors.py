from typing import Any, NoReturn

from fastapi import HTTPException, status
from pydantic import BaseModel

from app.device_lifecycle.errors import (
    ActiveDeletionCycleExists,
    DeletionCycleNotFound,
    DeletionReasonCorrectionInvalid,
    DeviceInRecycleBin,
    DeviceLifecycleError,
    DeviceNotFound,
    DeviceNotInRecycleBin,
    DeviceVersionConflict,
    IdempotencyConflict,
    InvalidDeletionReason,
    InvalidRetentionExpiry,
    InvalidStatusReason,
    InvalidStatusTransition,
)
from app.errors import (
    DeviceCategoriesNotFound,
    DeviceCategoryInUse,
    DeviceCategoryNameConflict,
    DeviceCodeConflict,
    DeviceCRUDError,
    ResponsibleUserUnavailable,
)


class ErrorDetail(BaseModel):
    detail: str


class ValidationErrorItem(BaseModel):
    loc: list[str | int]
    msg: str
    type: str
    input: Any = None
    ctx: dict[str, Any] | None = None


class ValidationErrorDetail(BaseModel):
    detail: list[ValidationErrorItem]


ValidationOrBusinessError = ValidationErrorDetail | ErrorDetail


def device_error_responses(
    *,
    not_found: bool = False,
    conflict: bool = False,
    business_422: bool = False,
) -> dict[int | str, dict[str, Any]]:
    responses: dict[int | str, dict[str, Any]] = {
        401: {
            "model": ErrorDetail,
            "description": "Authentication required",
        },
        403: {
            "model": ErrorDetail,
            "description": "Invalid credentials or insufficient privileges",
        },
    }
    if not_found:
        responses[404] = {
            "model": ErrorDetail,
            "description": "Device or device category not found",
        }
    if conflict:
        responses[409] = {
            "model": ErrorDetail,
            "description": "Device or device category conflict",
        }
    if business_422:
        responses[422] = {
            "model": ValidationOrBusinessError,
            "description": "Validation or device business rule error",
        }
    return responses


def raise_device_crud_error(exc: DeviceCRUDError) -> NoReturn:
    if isinstance(exc, DeviceCodeConflict):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Device code already exists",
        ) from exc
    if isinstance(exc, ResponsibleUserUnavailable):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Responsible user does not exist or is inactive",
        ) from exc
    if isinstance(exc, DeviceCategoriesNotFound):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="One or more device categories do not exist",
        ) from exc
    if isinstance(exc, DeviceCategoryInUse):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Device category is still referenced by devices",
        ) from exc
    if isinstance(exc, DeviceCategoryNameConflict):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Device category name already exists",
        ) from exc
    raise exc


def raise_device_lifecycle_error(exc: DeviceLifecycleError) -> NoReturn:
    if isinstance(exc, DeviceNotFound):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Device not found",
        ) from exc
    if isinstance(exc, DeletionCycleNotFound):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active deletion cycle not found",
        ) from exc
    if isinstance(
        exc,
        (
            ActiveDeletionCycleExists,
            DeviceVersionConflict,
            IdempotencyConflict,
            InvalidStatusTransition,
            DeviceInRecycleBin,
            DeviceNotInRecycleBin,
        ),
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    if isinstance(
        exc,
        (
            InvalidDeletionReason,
            InvalidRetentionExpiry,
            InvalidStatusReason,
            DeletionReasonCorrectionInvalid,
        ),
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    raise exc
