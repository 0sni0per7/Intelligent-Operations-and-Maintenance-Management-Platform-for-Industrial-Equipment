from datetime import datetime, timedelta

from app.device_lifecycle.errors import (
    DeviceInRecycleBin,
    InvalidDeletionReason,
    InvalidRetentionExpiry,
    InvalidStatusTransition,
)
from app.device_lifecycle.models import DeviceDeletionReason
from app.models import DeviceStatus

_STATUS_TRANSITIONS: dict[DeviceStatus, tuple[DeviceStatus, ...]] = {
    DeviceStatus.idle: (
        DeviceStatus.in_service,
        DeviceStatus.maintenance,
        DeviceStatus.out_of_service,
        DeviceStatus.retired,
    ),
    DeviceStatus.in_service: (
        DeviceStatus.idle,
        DeviceStatus.maintenance,
        DeviceStatus.out_of_service,
        DeviceStatus.retired,
    ),
    DeviceStatus.maintenance: (
        DeviceStatus.idle,
        DeviceStatus.in_service,
        DeviceStatus.out_of_service,
        DeviceStatus.retired,
    ),
    DeviceStatus.out_of_service: (
        DeviceStatus.idle,
        DeviceStatus.in_service,
        DeviceStatus.maintenance,
        DeviceStatus.retired,
    ),
    DeviceStatus.retired: (
        DeviceStatus.out_of_service,
        DeviceStatus.scrapped,
    ),
    DeviceStatus.scrapped: (),
}


def allowed_status_targets(current: DeviceStatus) -> tuple[DeviceStatus, ...]:
    return _STATUS_TRANSITIONS[current]


def validate_status_transition(
    current: DeviceStatus,
    target: DeviceStatus,
    *,
    in_recycle_bin: bool,
) -> None:
    if in_recycle_bin:
        raise DeviceInRecycleBin()
    if target not in allowed_status_targets(current):
        raise InvalidStatusTransition(current.value, target.value)


def validate_deletion_reason(
    reason_code: DeviceDeletionReason,
    reason_note: str | None,
) -> None:
    if reason_code is DeviceDeletionReason.OTHER and (
        reason_note is None or not reason_note.strip()
    ):
        raise InvalidDeletionReason(
            reason_code.value,
            "A note is required when the deletion reason is 'other'",
        )


def calculate_retention_expiry(
    deleted_at: datetime,
    retention_days: int,
) -> datetime:
    if retention_days < 0:
        raise InvalidRetentionExpiry("Retention days cannot be negative")
    return deleted_at + timedelta(days=retention_days)

