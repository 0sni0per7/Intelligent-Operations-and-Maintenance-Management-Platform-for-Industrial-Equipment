import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlmodel import Session

from app import crud
from app.core.config import settings
from app.device_lifecycle.commands import (
    adjust_deletion_retention,
    batch_soft_delete_devices,
    correct_deletion_reason,
    restore_device,
    soft_delete_device,
    transition_device_status,
)
from app.device_lifecycle.errors import (
    ActiveDeletionCycleExists,
    DeviceInRecycleBin,
    DeviceNotFound,
    DeviceVersionConflict,
    IdempotencyConflict,
    InvalidRetentionExpiry,
    InvalidStatusReason,
    InvalidStatusTransition,
)
from app.device_lifecycle.models import (
    DeviceDeletionCycle,
    DeviceDeletionEvent,
    DeviceDeletionEventType,
    DeviceDeletionReason,
    DeviceStatusEvent,
)
from app.device_lifecycle.schemas import (
    BatchDeleteItem,
    BatchDeleteRequest,
    DeviceDeletionReasonCorrectionRequest,
    DeviceRestoreRequest,
    DeviceRetentionUpdateRequest,
    DeviceSoftDeleteRequest,
    DeviceStatusTransitionRequest,
)
from app.models import Device, DeviceStatus, User
from tests.utils.device import create_random_device


def get_superuser(db: Session) -> User:
    user = crud.get_user_by_email(
        session=db,
        email=settings.FIRST_SUPERUSER,
    )
    assert user is not None
    return user


def test_soft_delete_creates_cycle_and_preserves_device(db: Session) -> None:
    actor = get_superuser(db)
    device = create_random_device(db, device_code="Eq-Delete")
    original_version = device.version

    result = soft_delete_device(
        session=db,
        device_id=device.id,
        actor=actor,
        command=DeviceSoftDeleteRequest(
            reason_code=DeviceDeletionReason.DATA_ERROR,
            expected_version=original_version,
            idempotency_key="delete-eq-1",
        ),
    )

    assert db.get(Device, device.id) is not None
    assert result.device.version == original_version + 1
    assert result.deletion_cycle.device_id == device.id
    assert result.deletion_cycle.closed_at is None
    assert result.deletion_cycle.reason_code == DeviceDeletionReason.DATA_ERROR.value


def test_soft_deleted_device_is_only_in_recycle_bin(db: Session) -> None:
    actor = get_superuser(db)
    device = create_random_device(db)

    soft_delete_device(
        session=db,
        device_id=device.id,
        actor=actor,
        command=DeviceSoftDeleteRequest(
            reason_code=DeviceDeletionReason.ELIMINATED,
            expected_version=device.version,
            idempotency_key="delete-visible-only-in-bin",
        ),
    )

    active_devices, active_count = crud.list_devices(session=db)
    assert all(item.id != device.id for item in active_devices)
    assert active_count == 0
    assert crud.get_device(session=db, device_id=device.id) is None

    from app.device_lifecycle.queries import list_recycle_bin

    recycle_entries, recycle_count = list_recycle_bin(session=db)
    assert [entry.device.id for entry in recycle_entries] == [device.id]
    assert recycle_count == 1


def test_second_delete_requires_the_original_idempotency_key(db: Session) -> None:
    actor = get_superuser(db)
    device = create_random_device(db)
    command = DeviceSoftDeleteRequest(
        reason_code=DeviceDeletionReason.DUPLICATE_ENTRY,
        expected_version=device.version,
        idempotency_key="delete-idempotent",
    )
    first = soft_delete_device(
        session=db,
        device_id=device.id,
        actor=actor,
        command=command,
    )
    repeated = soft_delete_device(
        session=db,
        device_id=device.id,
        actor=actor,
        command=command,
    )

    assert repeated.deletion_cycle.id == first.deletion_cycle.id

    with pytest.raises(ActiveDeletionCycleExists):
        soft_delete_device(
            session=db,
            device_id=device.id,
            actor=actor,
            command=DeviceSoftDeleteRequest(
                reason_code=DeviceDeletionReason.DEACTIVATED,
                expected_version=device.version,
                idempotency_key="delete-second-key",
            ),
        )

    with pytest.raises(IdempotencyConflict):
        soft_delete_device(
            session=db,
            device_id=device.id,
            actor=actor,
            command=DeviceSoftDeleteRequest(
                reason_code=DeviceDeletionReason.SCRAPPED,
                expected_version=device.version,
                idempotency_key="delete-idempotent",
            ),
        )


def test_restore_closes_cycle_and_preserves_status(db: Session) -> None:
    actor = get_superuser(db)
    device = create_random_device(db, status=DeviceStatus.maintenance)
    deletion = soft_delete_device(
        session=db,
        device_id=device.id,
        actor=actor,
        command=DeviceSoftDeleteRequest(
            reason_code=DeviceDeletionReason.DEACTIVATED,
            expected_version=device.version,
            idempotency_key="delete-before-restore",
        ),
    )

    restored = restore_device(
        session=db,
        device_id=device.id,
        actor=actor,
        command=DeviceRestoreRequest(
            expected_version=deletion.device.version,
            idempotency_key="restore-maintenance-device",
        ),
    )
    db.refresh(deletion.deletion_cycle)

    assert restored.status == DeviceStatus.maintenance
    assert deletion.deletion_cycle.closed_at is not None
    assert deletion.deletion_cycle.restored_at is not None
    assert crud.get_device(session=db, device_id=device.id) is not None


def test_repeat_delete_after_restore_creates_new_cycle(db: Session) -> None:
    actor = get_superuser(db)
    device = create_random_device(db)
    first = soft_delete_device(
        session=db,
        device_id=device.id,
        actor=actor,
        command=DeviceSoftDeleteRequest(
            reason_code=DeviceDeletionReason.DATA_ERROR,
            expected_version=device.version,
            idempotency_key="repeat-delete-first",
        ),
    )
    restore_device(
        session=db,
        device_id=device.id,
        actor=actor,
        command=DeviceRestoreRequest(
            expected_version=first.device.version,
            idempotency_key="repeat-delete-restore",
        ),
    )
    db.refresh(device)
    second = soft_delete_device(
        session=db,
        device_id=device.id,
        actor=actor,
        command=DeviceSoftDeleteRequest(
            reason_code=DeviceDeletionReason.DUPLICATE_ENTRY,
            expected_version=device.version,
            idempotency_key="repeat-delete-second",
        ),
    )
    db.refresh(first.deletion_cycle)

    assert first.deletion_cycle.closed_at is not None
    assert first.deletion_cycle.cycle_number == 1
    assert second.deletion_cycle.closed_at is None
    assert second.deletion_cycle.cycle_number == 2


def test_adjust_retention_updates_current_cycle_and_appends_event(
    db: Session,
) -> None:
    actor = get_superuser(db)
    device = create_random_device(db)
    deletion = soft_delete_device(
        session=db,
        device_id=device.id,
        actor=actor,
        command=DeviceSoftDeleteRequest(
            reason_code=DeviceDeletionReason.DATA_ERROR,
            expected_version=device.version,
            idempotency_key="delete-before-retention",
        ),
    )
    new_expiry = datetime.now(UTC) + timedelta(days=4000)

    adjusted = adjust_deletion_retention(
        session=db,
        device_id=device.id,
        actor=actor,
        command=DeviceRetentionUpdateRequest(
            retention_expires_at=new_expiry,
            change_reason="Legal review extended retention.",
            expected_version=deletion.device.version,
            idempotency_key="adjust-retention",
        ),
    )

    assert adjusted.deletion_cycle.retention_expires_at == new_expiry
    event = (
        db.exec(
            select(DeviceDeletionEvent).where(
                DeviceDeletionEvent.idempotency_key == "adjust-retention"
            )
        )
        .scalars()
        .one()
    )
    assert event.event_type == DeviceDeletionEventType.RETENTION_ADJUSTED.value
    assert event.new_retention_expires_at == new_expiry

    with pytest.raises(InvalidRetentionExpiry):
        adjust_deletion_retention(
            session=db,
            device_id=device.id,
            actor=actor,
            command=DeviceRetentionUpdateRequest(
                retention_expires_at=datetime.now(UTC) - timedelta(days=1),
                change_reason="Invalid expiry.",
                expected_version=adjusted.device.version,
                idempotency_key="adjust-retention-past",
            ),
        )


def test_reason_correction_is_append_only(db: Session) -> None:
    actor = get_superuser(db)
    device = create_random_device(db)
    deletion = soft_delete_device(
        session=db,
        device_id=device.id,
        actor=actor,
        command=DeviceSoftDeleteRequest(
            reason_code=DeviceDeletionReason.DATA_ERROR,
            expected_version=device.version,
            idempotency_key="delete-before-correction",
        ),
    )
    corrected = correct_deletion_reason(
        session=db,
        device_id=device.id,
        actor=actor,
        command=DeviceDeletionReasonCorrectionRequest(
            corrected_reason_code=DeviceDeletionReason.SCRAPPED,
            correction_note="The device had reached end of life.",
            expected_version=deletion.device.version,
            idempotency_key="correct-deletion-reason",
        ),
    )
    events = list(
        db.exec(
            select(DeviceDeletionEvent)
            .where(DeviceDeletionEvent.deletion_cycle_id == deletion.deletion_cycle.id)
            .order_by(DeviceDeletionEvent.created_at)
        )
        .scalars()
        .all()
    )

    assert [event.event_type for event in events] == [
        DeviceDeletionEventType.DELETED.value,
        DeviceDeletionEventType.REASON_CORRECTED.value,
    ]
    assert events[0].new_reason_code == DeviceDeletionReason.DATA_ERROR.value
    assert corrected.deletion_cycle.reason_code == DeviceDeletionReason.SCRAPPED.value


def test_soft_delete_rejects_stale_device_version(db: Session) -> None:
    actor = get_superuser(db)
    device = create_random_device(db)

    with pytest.raises(DeviceVersionConflict):
        soft_delete_device(
            session=db,
            device_id=device.id,
            actor=actor,
            command=DeviceSoftDeleteRequest(
                reason_code=DeviceDeletionReason.DATA_ERROR,
                expected_version=device.version + 1,
                idempotency_key="delete-stale-version",
            ),
        )

    count = db.exec(select(func.count()).select_from(DeviceDeletionCycle)).scalar_one()
    assert count == 0


def test_valid_status_transition_appends_event(db: Session) -> None:
    actor = get_superuser(db)
    device = create_random_device(db)
    original_version = device.version

    updated = transition_device_status(
        session=db,
        device_id=device.id,
        actor=actor,
        command=DeviceStatusTransitionRequest(
            target_status=DeviceStatus.in_service,
            reason="Commissioned for production.",
            expected_version=original_version,
            idempotency_key="status-idle-to-service",
        ),
    )

    event = (
        db.exec(
            select(DeviceStatusEvent).where(
                DeviceStatusEvent.idempotency_key == "status-idle-to-service"
            )
        )
        .scalars()
        .one()
    )
    assert updated.status == DeviceStatus.in_service
    assert updated.version == original_version + 1
    assert event.from_status == DeviceStatus.idle.value
    assert event.to_status == DeviceStatus.in_service.value
    assert event.version_before == original_version
    assert event.version_after == updated.version


def test_recycle_bin_device_cannot_transition_status(db: Session) -> None:
    actor = get_superuser(db)
    device = create_random_device(db)
    soft_delete_device(
        session=db,
        device_id=device.id,
        actor=actor,
        command=DeviceSoftDeleteRequest(
            reason_code=DeviceDeletionReason.DEACTIVATED,
            expected_version=device.version,
            idempotency_key="delete-before-status-transition",
        ),
    )

    with pytest.raises(DeviceInRecycleBin):
        transition_device_status(
            session=db,
            device_id=device.id,
            actor=actor,
            command=DeviceStatusTransitionRequest(
                target_status=DeviceStatus.in_service,
                reason="Attempted while deleted.",
                expected_version=device.version + 1,
                idempotency_key="status-on-deleted-device",
            ),
        )


def test_scrapped_is_terminal(db: Session) -> None:
    actor = get_superuser(db)
    device = create_random_device(db, status=DeviceStatus.retired)
    scrapped = transition_device_status(
        session=db,
        device_id=device.id,
        actor=actor,
        command=DeviceStatusTransitionRequest(
            target_status=DeviceStatus.scrapped,
            reason="End of life.",
            expected_version=device.version,
            idempotency_key="retired-to-scrapped",
        ),
    )

    with pytest.raises(InvalidStatusTransition):
        transition_device_status(
            session=db,
            device_id=device.id,
            actor=actor,
            command=DeviceStatusTransitionRequest(
                target_status=DeviceStatus.out_of_service,
                reason="Invalid revival.",
                expected_version=scrapped.version,
                idempotency_key="scrapped-to-out-of-service",
            ),
        )


def test_same_status_is_idempotent_and_does_not_append_event(db: Session) -> None:
    actor = get_superuser(db)
    device = create_random_device(db)

    unchanged = transition_device_status(
        session=db,
        device_id=device.id,
        actor=actor,
        command=DeviceStatusTransitionRequest(
            target_status=DeviceStatus.idle,
            reason="Already idle.",
            expected_version=device.version,
            idempotency_key="same-status-idempotent",
        ),
    )

    assert unchanged.status == DeviceStatus.idle
    assert unchanged.version == device.version
    event_count = db.exec(
        select(func.count()).select_from(DeviceStatusEvent)
    ).scalar_one()
    assert event_count == 0


def test_status_transition_requires_nonblank_reason(db: Session) -> None:
    actor = get_superuser(db)
    device = create_random_device(db)

    with pytest.raises(InvalidStatusReason):
        transition_device_status(
            session=db,
            device_id=device.id,
            actor=actor,
            command=DeviceStatusTransitionRequest(
                target_status=DeviceStatus.in_service,
                reason="   ",
                expected_version=device.version,
                idempotency_key="status-blank-reason",
            ),
        )


def test_transition_to_idle_does_not_require_a_reason(db: Session) -> None:
    actor = get_superuser(db)
    device = create_random_device(db, status=DeviceStatus.in_service)

    updated = transition_device_status(
        session=db,
        device_id=device.id,
        actor=actor,
        command=DeviceStatusTransitionRequest(
            target_status=DeviceStatus.idle,
            reason="",
            expected_version=device.version,
            idempotency_key="status-return-to-idle",
        ),
    )

    event = (
        db.exec(
            select(DeviceStatusEvent).where(
                DeviceStatusEvent.idempotency_key == "status-return-to-idle"
            )
        )
        .scalars()
        .one()
    )
    assert updated.status == DeviceStatus.idle
    assert event.reason == ""


def test_invalid_transition_is_rejected_before_reason_validation(
    db: Session,
) -> None:
    actor = get_superuser(db)
    device = create_random_device(db)

    with pytest.raises(InvalidStatusTransition):
        transition_device_status(
            session=db,
            device_id=device.id,
            actor=actor,
            command=DeviceStatusTransitionRequest(
                target_status=DeviceStatus.scrapped,
                reason="   ",
                expected_version=device.version,
                idempotency_key="invalid-transition-without-reason",
            ),
        )


def test_status_transition_idempotency_and_stale_version(db: Session) -> None:
    actor = get_superuser(db)
    device = create_random_device(db)
    original_version = device.version
    command = DeviceStatusTransitionRequest(
        target_status=DeviceStatus.maintenance,
        reason="Scheduled maintenance.",
        expected_version=original_version,
        idempotency_key="status-idempotent-maintenance",
    )
    updated = transition_device_status(
        session=db,
        device_id=device.id,
        actor=actor,
        command=command,
    )
    repeated = transition_device_status(
        session=db,
        device_id=device.id,
        actor=actor,
        command=command,
    )

    assert repeated.version == updated.version
    with pytest.raises(IdempotencyConflict):
        transition_device_status(
            session=db,
            device_id=device.id,
            actor=actor,
            command=DeviceStatusTransitionRequest.model_validate(
                {
                    **command.model_dump(),
                    "target_status": DeviceStatus.out_of_service,
                }
            ),
        )
    with pytest.raises(IdempotencyConflict):
        transition_device_status(
            session=db,
            device_id=device.id,
            actor=actor,
            command=DeviceStatusTransitionRequest.model_validate(
                {
                    **command.model_dump(),
                    "expected_version": command.expected_version + 1,
                }
            ),
        )
    with pytest.raises(DeviceVersionConflict):
        transition_device_status(
            session=db,
            device_id=device.id,
            actor=actor,
            command=DeviceStatusTransitionRequest(
                target_status=DeviceStatus.in_service,
                reason="Stale version.",
                expected_version=original_version,
                idempotency_key="status-stale-version",
            ),
        )


def test_status_transition_missing_device_raises(db: Session) -> None:
    actor = get_superuser(db)

    with pytest.raises(DeviceNotFound):
        transition_device_status(
            session=db,
            device_id=uuid.uuid4(),
            actor=actor,
            command=DeviceStatusTransitionRequest(
                target_status=DeviceStatus.in_service,
                reason="Missing device.",
                expected_version=1,
                idempotency_key="status-missing-device",
            ),
        )


def test_delete_idempotency_replay_requires_the_original_version(
    db: Session,
) -> None:
    actor = get_superuser(db)
    device = create_random_device(db)
    command = DeviceSoftDeleteRequest(
        reason_code=DeviceDeletionReason.DATA_ERROR,
        expected_version=device.version,
        idempotency_key="delete-replay-version",
    )
    soft_delete_device(
        session=db,
        device_id=device.id,
        actor=actor,
        command=command,
    )

    with pytest.raises(IdempotencyConflict):
        soft_delete_device(
            session=db,
            device_id=device.id,
            actor=actor,
            command=command.model_copy(
                update={"expected_version": command.expected_version + 1}
            ),
        )


def test_delete_idempotency_replay_requires_the_original_note(
    db: Session,
) -> None:
    actor = get_superuser(db)
    device = create_random_device(db)
    command = DeviceSoftDeleteRequest(
        reason_code=DeviceDeletionReason.OTHER,
        reason_note="Documented reason",
        expected_version=device.version,
        idempotency_key="delete-replay-note",
    )
    soft_delete_device(
        session=db,
        device_id=device.id,
        actor=actor,
        command=command,
    )

    with pytest.raises(IdempotencyConflict):
        soft_delete_device(
            session=db,
            device_id=device.id,
            actor=actor,
            command=command.model_copy(update={"reason_note": None}),
        )


def test_restore_retention_and_correction_replays_require_original_version(
    db: Session,
) -> None:
    actor = get_superuser(db)
    device = create_random_device(db)
    deletion = soft_delete_device(
        session=db,
        device_id=device.id,
        actor=actor,
        command=DeviceSoftDeleteRequest(
            reason_code=DeviceDeletionReason.DATA_ERROR,
            expected_version=device.version,
            idempotency_key="other-replays-delete",
        ),
    )
    retention = DeviceRetentionUpdateRequest(
        retention_expires_at=datetime.now(UTC) + timedelta(days=4000),
        change_reason="Legal hold",
        expected_version=deletion.device.version,
        idempotency_key="other-replays-retention",
    )
    retention_result = adjust_deletion_retention(
        session=db,
        device_id=device.id,
        actor=actor,
        command=retention,
    )
    with pytest.raises(IdempotencyConflict):
        adjust_deletion_retention(
            session=db,
            device_id=device.id,
            actor=actor,
            command=retention.model_copy(
                update={"expected_version": retention.expected_version + 1}
            ),
        )

    correction = DeviceDeletionReasonCorrectionRequest(
        corrected_reason_code=DeviceDeletionReason.SCRAPPED,
        correction_note="End-of-life correction",
        expected_version=retention_result.device.version,
        idempotency_key="other-replays-correction",
    )
    correction_result = correct_deletion_reason(
        session=db,
        device_id=device.id,
        actor=actor,
        command=correction,
    )
    with pytest.raises(IdempotencyConflict):
        correct_deletion_reason(
            session=db,
            device_id=device.id,
            actor=actor,
            command=correction.model_copy(
                update={"expected_version": correction.expected_version + 1}
            ),
        )

    restore = DeviceRestoreRequest(
        expected_version=correction_result.device.version,
        idempotency_key="other-replays-restore",
    )
    restore_device(
        session=db,
        device_id=device.id,
        actor=actor,
        command=restore,
    )
    with pytest.raises(IdempotencyConflict):
        restore_device(
            session=db,
            device_id=device.id,
            actor=actor,
            command=restore.model_copy(
                update={"expected_version": restore.expected_version + 1}
            ),
        )


def test_idempotency_is_rechecked_after_acquiring_the_device_lock(
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.device_lifecycle import commands

    actor = get_superuser(db)
    device = create_random_device(db)
    command = DeviceSoftDeleteRequest(
        reason_code=DeviceDeletionReason.DATA_ERROR,
        expected_version=device.version,
        idempotency_key="delete-lock-recheck",
    )
    soft_delete_device(
        session=db,
        device_id=device.id,
        actor=actor,
        command=command,
    )
    original_get_event = commands._get_event
    observations = iter((None,))

    def hide_first_lookup(
        session: Session,
        idempotency_key: str,
    ) -> DeviceDeletionEvent | None:
        hidden = next(observations, "visible")
        if hidden is None:
            return None
        return original_get_event(session, idempotency_key)

    monkeypatch.setattr(commands, "_get_event", hide_first_lookup)

    with pytest.raises(IdempotencyConflict):
        soft_delete_device(
            session=db,
            device_id=device.id,
            actor=actor,
            command=command.model_copy(
                update={"expected_version": command.expected_version + 1}
            ),
        )


def test_batch_delete_contains_database_error_to_one_item(
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from sqlalchemy.exc import OperationalError

    from app.device_lifecycle import commands

    actor = get_superuser(db)
    first = create_random_device(db)
    second = create_random_device(db)
    original_command = commands.soft_delete_device

    def flaky_command(**kwargs: object) -> object:
        if kwargs["device_id"] == first.id:
            raise OperationalError(
                "UPDATE device SET version = version + 1",
                {},
                Exception("simulated connection loss"),
            )
        return original_command(**kwargs)

    monkeypatch.setattr(commands, "soft_delete_device", flaky_command)
    result = batch_soft_delete_devices(
        session=db,
        actor=actor,
        request=BatchDeleteRequest(
            items=[
                BatchDeleteItem(
                    device_id=first.id,
                    reason_code=DeviceDeletionReason.DATA_ERROR,
                    expected_version=first.version,
                    idempotency_key="batch-db-error-first",
                ),
                BatchDeleteItem(
                    device_id=second.id,
                    reason_code=DeviceDeletionReason.DATA_ERROR,
                    expected_version=second.version,
                    idempotency_key="batch-db-error-second",
                ),
            ]
        ),
    )

    assert result.succeeded == 1
    assert result.failed == 1
    assert result.results[0].message == "Database operation failed"
    assert result.results[1].success is True
