from datetime import UTC, datetime, timedelta

import pytest

from app.device_lifecycle.errors import (
    DeviceInRecycleBin,
    InvalidDeletionReason,
    InvalidStatusTransition,
)
from app.device_lifecycle.models import DeviceDeletionReason
from app.device_lifecycle.rules import (
    allowed_status_targets,
    calculate_retention_expiry,
    validate_deletion_reason,
    validate_status_transition,
)
from app.models import DeviceStatus


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (DeviceStatus.idle, DeviceStatus.in_service),
        (DeviceStatus.idle, DeviceStatus.maintenance),
        (DeviceStatus.idle, DeviceStatus.out_of_service),
        (DeviceStatus.idle, DeviceStatus.retired),
        (DeviceStatus.in_service, DeviceStatus.idle),
        (DeviceStatus.in_service, DeviceStatus.maintenance),
        (DeviceStatus.in_service, DeviceStatus.out_of_service),
        (DeviceStatus.in_service, DeviceStatus.retired),
        (DeviceStatus.maintenance, DeviceStatus.idle),
        (DeviceStatus.maintenance, DeviceStatus.in_service),
        (DeviceStatus.maintenance, DeviceStatus.out_of_service),
        (DeviceStatus.maintenance, DeviceStatus.retired),
        (DeviceStatus.out_of_service, DeviceStatus.idle),
        (DeviceStatus.out_of_service, DeviceStatus.in_service),
        (DeviceStatus.out_of_service, DeviceStatus.maintenance),
        (DeviceStatus.out_of_service, DeviceStatus.retired),
        (DeviceStatus.retired, DeviceStatus.out_of_service),
        (DeviceStatus.retired, DeviceStatus.scrapped),
    ],
)
def test_allowed_status_transitions(
    current: DeviceStatus,
    target: DeviceStatus,
) -> None:
    validate_status_transition(current, target, in_recycle_bin=False)


def test_allowed_status_targets_match_the_confirmed_matrix() -> None:
    assert allowed_status_targets(DeviceStatus.idle) == (
        DeviceStatus.in_service,
        DeviceStatus.maintenance,
        DeviceStatus.out_of_service,
        DeviceStatus.retired,
    )
    assert allowed_status_targets(DeviceStatus.retired) == (
        DeviceStatus.out_of_service,
        DeviceStatus.scrapped,
    )
    assert allowed_status_targets(DeviceStatus.scrapped) == ()


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (DeviceStatus.idle, DeviceStatus.scrapped),
        (DeviceStatus.in_service, DeviceStatus.scrapped),
        (DeviceStatus.maintenance, DeviceStatus.scrapped),
        (DeviceStatus.out_of_service, DeviceStatus.scrapped),
        (DeviceStatus.scrapped, DeviceStatus.idle),
        (DeviceStatus.scrapped, DeviceStatus.out_of_service),
    ],
)
def test_rejected_status_transitions(
    current: DeviceStatus,
    target: DeviceStatus,
) -> None:
    with pytest.raises(InvalidStatusTransition):
        validate_status_transition(current, target, in_recycle_bin=False)


def test_status_matrix_has_no_unlisted_transitions() -> None:
    all_statuses = set(DeviceStatus)
    for current in all_statuses:
        allowed = set(allowed_status_targets(current))
        for target in all_statuses - {current}:
            if target in allowed:
                validate_status_transition(
                    current,
                    target,
                    in_recycle_bin=False,
                )
            else:
                with pytest.raises(InvalidStatusTransition):
                    validate_status_transition(
                        current,
                        target,
                        in_recycle_bin=False,
                    )


def test_recycle_bin_rejects_all_status_transitions() -> None:
    with pytest.raises(DeviceInRecycleBin):
        validate_status_transition(
            DeviceStatus.idle,
            DeviceStatus.in_service,
            in_recycle_bin=True,
        )


def test_other_deletion_reason_requires_nonblank_note() -> None:
    with pytest.raises(InvalidDeletionReason):
        validate_deletion_reason(DeviceDeletionReason.OTHER, None)
    with pytest.raises(InvalidDeletionReason):
        validate_deletion_reason(DeviceDeletionReason.OTHER, "   ")

    validate_deletion_reason(DeviceDeletionReason.OTHER, "Device reached end of life")


@pytest.mark.parametrize(
    "reason_code",
    [
        DeviceDeletionReason.SCRAPPED,
        DeviceDeletionReason.ELIMINATED,
        DeviceDeletionReason.DEACTIVATED,
        DeviceDeletionReason.DUPLICATE_ENTRY,
        DeviceDeletionReason.DATA_ERROR,
    ],
)
def test_non_other_deletion_reason_does_not_require_note(
    reason_code: DeviceDeletionReason,
) -> None:
    validate_deletion_reason(reason_code, None)


def test_retention_expiry_uses_original_deletion_time() -> None:
    deleted_at = datetime(2026, 12, 7, tzinfo=UTC)

    expires_at = calculate_retention_expiry(deleted_at, 3650)

    assert expires_at == deleted_at + timedelta(days=3650)
