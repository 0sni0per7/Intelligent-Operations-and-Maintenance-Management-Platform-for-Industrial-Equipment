import uuid
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.device_lifecycle.models import (
    DeviceDeletionCycle,
    DeviceDeletionEvent,
    DeviceDeletionEventType,
    DeviceDeletionReason,
    DeviceStatusEvent,
)
from app.device_lifecycle.schemas import (
    DeviceDeletionReasonCorrectionRequest,
    DeviceRetentionUpdateRequest,
)
from app.models import Device
from tests.utils.device import create_random_device


def add_lifecycle_test_cycle(
    db: Session,
    device_id: uuid.UUID,
    *,
    cycle_number: int = 1,
) -> DeviceDeletionCycle:
    cycle = DeviceDeletionCycle(
        device_id=device_id,
        cycle_number=cycle_number,
        deleted_at=datetime.now(UTC),
        deleted_by_id=uuid.uuid4(),
        deleted_by_snapshot="test user",
        reason_code=DeviceDeletionReason.DATA_ERROR.value,
        retention_expires_at=datetime.now(UTC) + timedelta(days=3650),
        version=1,
    )
    db.add(cycle)
    db.flush()
    return cycle


def test_device_defaults_to_version_one(db: Session) -> None:
    device = create_random_device(db)

    assert device.version == 1


def test_only_one_active_deletion_cycle_is_allowed(db: Session) -> None:
    device = create_random_device(db)
    add_lifecycle_test_cycle(db, device.id)

    with pytest.raises(IntegrityError):
        add_lifecycle_test_cycle(db, device.id, cycle_number=2)


def test_lifecycle_event_idempotency_keys_are_unique(db: Session) -> None:
    device = create_random_device(db)
    cycle = add_lifecycle_test_cycle(db, device.id)
    first = DeviceDeletionEvent(
        deletion_cycle_id=cycle.id,
        device_id=device.id,
        device_version_before=device.version,
        event_type=DeviceDeletionEventType.DELETED.value,
        actor_id=uuid.uuid4(),
        actor_snapshot="test user",
        idempotency_key="duplicate-lifecycle-event",
        created_at=datetime.now(UTC),
    )
    duplicate = DeviceDeletionEvent(
        deletion_cycle_id=cycle.id,
        device_id=device.id,
        device_version_before=device.version,
        event_type=DeviceDeletionEventType.DELETED.value,
        actor_id=uuid.uuid4(),
        actor_snapshot="test user",
        idempotency_key="duplicate-lifecycle-event",
        created_at=datetime.now(UTC),
    )
    db.add(first)
    db.flush()
    db.add(duplicate)

    with pytest.raises(IntegrityError):
        db.flush()


def test_other_deletion_reason_requires_note(db: Session) -> None:
    device = create_random_device(db)
    cycle = add_lifecycle_test_cycle(db, device.id)

    cycle.reason_code = DeviceDeletionReason.OTHER.value

    with pytest.raises(IntegrityError):
        db.flush()


def test_status_events_preserve_opaque_device_identity(
    db: Session,
) -> None:
    device = create_random_device(db)
    event = DeviceStatusEvent(
        device_id=device.id,
        from_status=None,
        to_status="idle",
        reason="Device created",
        actor_id=uuid.uuid4(),
        actor_snapshot="test user",
        version_before=0,
        version_after=1,
        idempotency_key="device-status-identity-preserved",
        occurred_at=datetime.now(UTC),
    )
    db.add(event)
    db.flush()

    assert db.get(Device, device.id) is not None
    assert event.device_id == device.id


def test_retention_change_reason_rejects_whitespace_only() -> None:
    with pytest.raises(ValidationError):
        DeviceRetentionUpdateRequest(
            retention_expires_at=datetime.now(UTC) + timedelta(days=1),
            change_reason="   ",
            expected_version=1,
            idempotency_key="blank-retention-reason",
        )


def test_reason_correction_note_rejects_whitespace_only() -> None:
    with pytest.raises(ValidationError):
        DeviceDeletionReasonCorrectionRequest(
            corrected_reason_code=DeviceDeletionReason.DATA_ERROR,
            correction_note="   ",
            expected_version=1,
            idempotency_key="blank-correction-note",
        )
