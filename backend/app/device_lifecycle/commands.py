import uuid
from datetime import UTC, datetime

from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session, col, select

from app.core.config import settings
from app.device_history.commands import HistoryActor, append_device_history_revision
from app.device_history.models import (
    DeviceHistoryEvidenceType,
    DeviceHistoryOperationType,
)
from app.device_lifecycle.errors import (
    ActiveDeletionCycleExists,
    DeletionCycleNotFound,
    DeviceInRecycleBin,
    DeviceLifecycleError,
    DeviceNotFound,
    DeviceNotInRecycleBin,
    DeviceVersionConflict,
    IdempotencyConflict,
    InvalidRetentionExpiry,
    InvalidStatusReason,
)
from app.device_lifecycle.models import (
    DeviceDeletionCycle,
    DeviceDeletionEvent,
    DeviceDeletionEventType,
    DeviceStatusEvent,
)
from app.device_lifecycle.rules import (
    calculate_retention_expiry,
    validate_deletion_reason,
    validate_status_transition,
)
from app.device_lifecycle.schemas import (
    BatchDeleteRequest,
    BatchOperationItemResult,
    BatchOperationResult,
    BatchRestoreRequest,
    DeviceDeletionCommandResult,
    DeviceDeletionReasonCorrectionRequest,
    DeviceRestoreRequest,
    DeviceRetentionUpdateRequest,
    DeviceSoftDeleteRequest,
    DeviceStatusTransitionRequest,
)
from app.models import Device, DeviceStatus, User

_UNSET = object()


def _now() -> datetime:
    return datetime.now(UTC)


def _actor_snapshot(actor: User) -> str:
    return actor.full_name or str(actor.email)


def _get_device_for_update(session: Session, device_id: uuid.UUID) -> Device:
    device = session.exec(
        select(Device).where(Device.id == device_id).with_for_update()
    ).one_or_none()
    if device is None:
        raise DeviceNotFound(device_id)
    return device


def _get_active_cycle_for_update(
    session: Session,
    device_id: uuid.UUID,
) -> DeviceDeletionCycle:
    cycle = session.exec(
        select(DeviceDeletionCycle)
        .where(
            DeviceDeletionCycle.device_id == device_id,
            col(DeviceDeletionCycle.closed_at).is_(None),
        )
        .with_for_update()
    ).one_or_none()
    if cycle is None:
        raise DeviceNotInRecycleBin(device_id)
    return cycle


def _get_event(
    session: Session,
    idempotency_key: str,
) -> DeviceDeletionEvent | None:
    return session.exec(
        select(DeviceDeletionEvent).where(
            DeviceDeletionEvent.idempotency_key == idempotency_key
        )
    ).first()


def _deletion_event_result(
    session: Session,
    event: DeviceDeletionEvent,
    *,
    device_id: uuid.UUID,
    event_type: DeviceDeletionEventType,
    actor: User,
    expected_version: int,
    new_reason_code: str | None | object = _UNSET,
    note: str | None | object = _UNSET,
    new_retention_expires_at: datetime | None | object = _UNSET,
) -> DeviceDeletionCommandResult:
    if (
        event.device_id != device_id
        or event.event_type != event_type.value
        or event.actor_id != actor.id
        or event.device_version_before != expected_version
        or (new_reason_code is not _UNSET and event.new_reason_code != new_reason_code)
        or (note is not _UNSET and event.note != note)
        or (
            new_retention_expires_at is not _UNSET
            and event.new_retention_expires_at != new_retention_expires_at
        )
    ):
        raise IdempotencyConflict(event.idempotency_key)

    cycle = session.get(DeviceDeletionCycle, event.deletion_cycle_id)
    device = session.get(Device, device_id)
    if cycle is None or device is None:
        raise DeviceNotFound(device_id)
    return DeviceDeletionCommandResult(device=device, deletion_cycle=cycle)


def _assert_version(device: Device, expected_version: int) -> None:
    if device.version != expected_version:
        raise DeviceVersionConflict(expected_version, device.version)


def _normalized_note(note: str | None) -> str | None:
    if note is None:
        return None
    normalized = note.strip()
    return normalized or None


def soft_delete_device(
    *,
    session: Session,
    device_id: uuid.UUID,
    actor: User,
    command: DeviceSoftDeleteRequest,
    now: datetime | None = None,
) -> DeviceDeletionCommandResult:
    event = _get_event(session, command.idempotency_key)
    if event is not None:
        return _deletion_event_result(
            session,
            event,
            device_id=device_id,
            event_type=DeviceDeletionEventType.DELETED,
            actor=actor,
            expected_version=command.expected_version,
            new_reason_code=command.reason_code.value,
            note=_normalized_note(command.reason_note),
        )

    device = _get_device_for_update(session, device_id)
    event = _get_event(session, command.idempotency_key)
    if event is not None:
        return _deletion_event_result(
            session,
            event,
            device_id=device_id,
            event_type=DeviceDeletionEventType.DELETED,
            actor=actor,
            expected_version=command.expected_version,
            new_reason_code=command.reason_code.value,
            note=_normalized_note(command.reason_note),
        )
    _assert_version(device, command.expected_version)
    reason_note = _normalized_note(command.reason_note)
    validate_deletion_reason(command.reason_code, reason_note)

    active_cycle = session.exec(
        select(DeviceDeletionCycle).where(
            DeviceDeletionCycle.device_id == device_id,
            col(DeviceDeletionCycle.closed_at).is_(None),
        )
    ).first()
    if active_cycle is not None:
        raise ActiveDeletionCycleExists(device_id)

    deleted_at = now or _now()
    max_cycle = session.exec(
        select(func.max(DeviceDeletionCycle.cycle_number)).where(
            DeviceDeletionCycle.device_id == device_id
        )
    ).one()
    cycle = DeviceDeletionCycle(
        device_id=device.id,
        cycle_number=(max_cycle or 0) + 1,
        deleted_at=deleted_at,
        deleted_by_id=actor.id,
        deleted_by_snapshot=_actor_snapshot(actor),
        reason_code=command.reason_code.value,
        reason_note=reason_note,
        retention_expires_at=calculate_retention_expiry(
            deleted_at,
            settings.DEVICE_DELETION_RETENTION_DAYS,
        ),
    )
    version_before = device.version
    session.add(cycle)
    session.flush()
    deletion_event = DeviceDeletionEvent(
        deletion_cycle_id=cycle.id,
        device_id=device.id,
        device_version_before=version_before,
        event_type=DeviceDeletionEventType.DELETED.value,
        new_reason_code=command.reason_code.value,
        new_retention_expires_at=cycle.retention_expires_at,
        note=reason_note,
        actor_id=actor.id,
        actor_snapshot=_actor_snapshot(actor),
        created_at=deleted_at,
        idempotency_key=command.idempotency_key,
    )
    session.add(deletion_event)
    device.version += 1
    session.add(device)
    append_device_history_revision(
        session=session,
        device=device,
        operation_type=DeviceHistoryOperationType.DEVICE_SOFT_DELETED,
        actor=HistoryActor.from_user(actor),
        occurred_at=deleted_at,
        reason=reason_note or command.reason_code.value,
        evidence_type=DeviceHistoryEvidenceType.DELETION_EVENT,
        evidence_id=deletion_event.id,
    )
    session.flush()
    return DeviceDeletionCommandResult(device=device, deletion_cycle=cycle)


def restore_device(
    *,
    session: Session,
    device_id: uuid.UUID,
    actor: User,
    command: DeviceRestoreRequest,
    now: datetime | None = None,
) -> Device:
    event = _get_event(session, command.idempotency_key)
    if event is not None:
        return _deletion_event_result(
            session,
            event,
            device_id=device_id,
            event_type=DeviceDeletionEventType.RESTORED,
            actor=actor,
            expected_version=command.expected_version,
        ).device

    device = _get_device_for_update(session, device_id)
    event = _get_event(session, command.idempotency_key)
    if event is not None:
        return _deletion_event_result(
            session,
            event,
            device_id=device_id,
            event_type=DeviceDeletionEventType.RESTORED,
            actor=actor,
            expected_version=command.expected_version,
        ).device
    _assert_version(device, command.expected_version)
    try:
        cycle = _get_active_cycle_for_update(session, device_id)
    except DeviceNotInRecycleBin as exc:
        raise DeletionCycleNotFound(device_id) from exc

    restored_at = now or _now()
    version_before = device.version
    cycle.restored_at = restored_at
    cycle.closed_at = restored_at
    cycle.version += 1
    device.version += 1
    session.add(cycle)
    session.add(device)
    deletion_event = DeviceDeletionEvent(
        deletion_cycle_id=cycle.id,
        device_id=device.id,
        device_version_before=version_before,
        event_type=DeviceDeletionEventType.RESTORED.value,
        previous_reason_code=cycle.reason_code,
        new_reason_code=cycle.reason_code,
        previous_retention_expires_at=cycle.retention_expires_at,
        new_retention_expires_at=cycle.retention_expires_at,
        actor_id=actor.id,
        actor_snapshot=_actor_snapshot(actor),
        created_at=restored_at,
        idempotency_key=command.idempotency_key,
    )
    session.add(deletion_event)
    append_device_history_revision(
        session=session,
        device=device,
        operation_type=DeviceHistoryOperationType.DEVICE_RESTORED,
        actor=HistoryActor.from_user(actor),
        occurred_at=restored_at,
        evidence_type=DeviceHistoryEvidenceType.DELETION_EVENT,
        evidence_id=deletion_event.id,
    )
    session.flush()
    return device


def adjust_deletion_retention(
    *,
    session: Session,
    device_id: uuid.UUID,
    actor: User,
    command: DeviceRetentionUpdateRequest,
    now: datetime | None = None,
) -> DeviceDeletionCommandResult:
    event = _get_event(session, command.idempotency_key)
    if event is not None:
        return _deletion_event_result(
            session,
            event,
            device_id=device_id,
            event_type=DeviceDeletionEventType.RETENTION_ADJUSTED,
            actor=actor,
            expected_version=command.expected_version,
            note=command.change_reason,
            new_retention_expires_at=command.retention_expires_at,
        )

    device = _get_device_for_update(session, device_id)
    event = _get_event(session, command.idempotency_key)
    if event is not None:
        return _deletion_event_result(
            session,
            event,
            device_id=device_id,
            event_type=DeviceDeletionEventType.RETENTION_ADJUSTED,
            actor=actor,
            expected_version=command.expected_version,
            note=command.change_reason,
            new_retention_expires_at=command.retention_expires_at,
        )
    _assert_version(device, command.expected_version)
    cycle = _get_active_cycle_for_update(session, device_id)
    current_time = now or _now()
    if (
        command.retention_expires_at.tzinfo is None
        or command.retention_expires_at <= current_time
        or command.retention_expires_at <= cycle.deleted_at
    ):
        raise InvalidRetentionExpiry(
            "Retention expiry must be timezone-aware and in the future"
        )

    previous_expiry = cycle.retention_expires_at
    version_before = device.version
    cycle.retention_expires_at = command.retention_expires_at
    cycle.version += 1
    device.version += 1
    session.add(cycle)
    session.add(device)
    deletion_event = DeviceDeletionEvent(
        deletion_cycle_id=cycle.id,
        device_id=device.id,
        device_version_before=version_before,
        event_type=DeviceDeletionEventType.RETENTION_ADJUSTED.value,
        previous_reason_code=cycle.reason_code,
        new_reason_code=cycle.reason_code,
        previous_retention_expires_at=previous_expiry,
        new_retention_expires_at=command.retention_expires_at,
        note=command.change_reason,
        actor_id=actor.id,
        actor_snapshot=_actor_snapshot(actor),
        created_at=current_time,
        idempotency_key=command.idempotency_key,
    )
    session.add(deletion_event)
    append_device_history_revision(
        session=session,
        device=device,
        operation_type=DeviceHistoryOperationType.DELETION_RETENTION_ADJUSTED,
        actor=HistoryActor.from_user(actor),
        occurred_at=current_time,
        reason=command.change_reason,
        evidence_type=DeviceHistoryEvidenceType.DELETION_EVENT,
        evidence_id=deletion_event.id,
    )
    session.flush()
    return DeviceDeletionCommandResult(device=device, deletion_cycle=cycle)


def correct_deletion_reason(
    *,
    session: Session,
    device_id: uuid.UUID,
    actor: User,
    command: DeviceDeletionReasonCorrectionRequest,
    now: datetime | None = None,
) -> DeviceDeletionCommandResult:
    event = _get_event(session, command.idempotency_key)
    if event is not None:
        return _deletion_event_result(
            session,
            event,
            device_id=device_id,
            event_type=DeviceDeletionEventType.REASON_CORRECTED,
            actor=actor,
            expected_version=command.expected_version,
            new_reason_code=command.corrected_reason_code.value,
            note=command.correction_note,
        )

    device = _get_device_for_update(session, device_id)
    event = _get_event(session, command.idempotency_key)
    if event is not None:
        return _deletion_event_result(
            session,
            event,
            device_id=device_id,
            event_type=DeviceDeletionEventType.REASON_CORRECTED,
            actor=actor,
            expected_version=command.expected_version,
            new_reason_code=command.corrected_reason_code.value,
            note=command.correction_note,
        )
    _assert_version(device, command.expected_version)
    cycle = _get_active_cycle_for_update(session, device_id)
    validate_deletion_reason(
        command.corrected_reason_code,
        command.correction_note,
    )

    previous_reason = cycle.reason_code
    version_before = device.version
    cycle.reason_code = command.corrected_reason_code.value
    cycle.reason_note = command.correction_note
    cycle.version += 1
    device.version += 1
    session.add(cycle)
    session.add(device)
    corrected_at = now or _now()
    deletion_event = DeviceDeletionEvent(
        deletion_cycle_id=cycle.id,
        device_id=device.id,
        device_version_before=version_before,
        event_type=DeviceDeletionEventType.REASON_CORRECTED.value,
        previous_reason_code=previous_reason,
        new_reason_code=command.corrected_reason_code.value,
        previous_retention_expires_at=cycle.retention_expires_at,
        new_retention_expires_at=cycle.retention_expires_at,
        note=command.correction_note,
        actor_id=actor.id,
        actor_snapshot=_actor_snapshot(actor),
        created_at=corrected_at,
        idempotency_key=command.idempotency_key,
    )
    session.add(deletion_event)
    append_device_history_revision(
        session=session,
        device=device,
        operation_type=DeviceHistoryOperationType.DELETION_REASON_CORRECTED,
        actor=HistoryActor.from_user(actor),
        occurred_at=corrected_at,
        reason=command.correction_note,
        evidence_type=DeviceHistoryEvidenceType.DELETION_EVENT,
        evidence_id=deletion_event.id,
    )
    session.flush()
    return DeviceDeletionCommandResult(device=device, deletion_cycle=cycle)


def transition_device_status(
    *,
    session: Session,
    device_id: uuid.UUID,
    actor: User,
    command: DeviceStatusTransitionRequest,
    now: datetime | None = None,
) -> Device:
    reason = command.reason
    event = session.exec(
        select(DeviceStatusEvent).where(
            DeviceStatusEvent.idempotency_key == command.idempotency_key
        )
    ).first()
    if event is not None:
        if (
            event.device_id != device_id
            or event.to_status != command.target_status.value
            or event.reason != reason
            or event.actor_id != actor.id
            or event.version_before != command.expected_version
        ):
            raise IdempotencyConflict(command.idempotency_key)
        device = session.get(Device, device_id)
        if device is None:
            raise DeviceNotFound(device_id)
        return device

    device = _get_device_for_update(session, device_id)
    event = session.exec(
        select(DeviceStatusEvent).where(
            DeviceStatusEvent.idempotency_key == command.idempotency_key
        )
    ).first()
    if event is not None:
        if (
            event.device_id != device_id
            or event.to_status != command.target_status.value
            or event.reason != reason
            or event.actor_id != actor.id
            or event.version_before != command.expected_version
        ):
            raise IdempotencyConflict(command.idempotency_key)
        return device
    active_cycle = session.exec(
        select(DeviceDeletionCycle).where(
            DeviceDeletionCycle.device_id == device_id,
            col(DeviceDeletionCycle.closed_at).is_(None),
        )
    ).first()
    if active_cycle is not None:
        raise DeviceInRecycleBin(device_id)
    _assert_version(device, command.expected_version)

    current_status = DeviceStatus(device.status)
    if current_status is command.target_status:
        return device
    validate_status_transition(
        current_status,
        command.target_status,
        in_recycle_bin=False,
    )
    if command.target_status is not DeviceStatus.idle and not reason:
        raise InvalidStatusReason()

    occurred_at = now or _now()
    version_before = device.version
    device.status = command.target_status
    device.version += 1
    session.add(device)
    status_event = DeviceStatusEvent(
        device_id=device.id,
        from_status=current_status.value,
        to_status=command.target_status.value,
        reason=reason,
        actor_id=actor.id,
        actor_snapshot=_actor_snapshot(actor),
        version_before=version_before,
        version_after=device.version,
        occurred_at=occurred_at,
        idempotency_key=command.idempotency_key,
    )
    session.add(status_event)
    append_device_history_revision(
        session=session,
        device=device,
        operation_type=DeviceHistoryOperationType.STATUS_CHANGED,
        actor=HistoryActor.from_user(actor),
        occurred_at=occurred_at,
        reason=reason,
        evidence_type=DeviceHistoryEvidenceType.STATUS_EVENT,
        evidence_id=status_event.id,
    )
    session.flush()
    return device


def batch_soft_delete_devices(
    *,
    session: Session,
    actor: User,
    request: BatchDeleteRequest,
) -> BatchOperationResult:
    results: list[BatchOperationItemResult] = []
    for item in request.items:
        try:
            with session.begin_nested():
                result = soft_delete_device(
                    session=session,
                    device_id=item.device_id,
                    actor=actor,
                    command=DeviceSoftDeleteRequest(
                        reason_code=item.reason_code,
                        reason_note=item.reason_note,
                        expected_version=item.expected_version,
                        idempotency_key=item.idempotency_key,
                    ),
                )
                session.flush()
            session.commit()
            results.append(
                BatchOperationItemResult(
                    device_id=item.device_id,
                    success=True,
                    message="Device moved to recycle bin",
                    device_code=result.device.device_code,
                    device_version=result.device.version,
                )
            )
        except DeviceLifecycleError as exc:
            session.rollback()
            failed_device = session.get(Device, item.device_id)
            results.append(
                BatchOperationItemResult(
                    device_id=item.device_id,
                    success=False,
                    message=str(exc),
                    device_code=(
                        failed_device.device_code if failed_device is not None else None
                    ),
                    device_version=(
                        failed_device.version if failed_device is not None else None
                    ),
                )
            )
        except SQLAlchemyError:
            session.rollback()
            failed_device = session.get(Device, item.device_id)
            results.append(
                BatchOperationItemResult(
                    device_id=item.device_id,
                    success=False,
                    message="Database operation failed",
                    device_code=(
                        failed_device.device_code if failed_device is not None else None
                    ),
                    device_version=(
                        failed_device.version if failed_device is not None else None
                    ),
                )
            )
    succeeded = sum(item.success for item in results)
    return BatchOperationResult(
        results=results,
        succeeded=succeeded,
        failed=len(results) - succeeded,
    )


def batch_restore_devices(
    *,
    session: Session,
    actor: User,
    request: BatchRestoreRequest,
) -> BatchOperationResult:
    results: list[BatchOperationItemResult] = []
    for item in request.items:
        try:
            with session.begin_nested():
                device = restore_device(
                    session=session,
                    device_id=item.device_id,
                    actor=actor,
                    command=DeviceRestoreRequest(
                        expected_version=item.expected_version,
                        idempotency_key=item.idempotency_key,
                    ),
                )
                session.flush()
            session.commit()
            results.append(
                BatchOperationItemResult(
                    device_id=item.device_id,
                    success=True,
                    message="Device restored",
                    device_code=device.device_code,
                    device_version=device.version,
                )
            )
        except DeviceLifecycleError as exc:
            session.rollback()
            failed_device = session.get(Device, item.device_id)
            results.append(
                BatchOperationItemResult(
                    device_id=item.device_id,
                    success=False,
                    message=str(exc),
                    device_code=(
                        failed_device.device_code if failed_device is not None else None
                    ),
                    device_version=(
                        failed_device.version if failed_device is not None else None
                    ),
                )
            )
        except SQLAlchemyError:
            session.rollback()
            failed_device = session.get(Device, item.device_id)
            results.append(
                BatchOperationItemResult(
                    device_id=item.device_id,
                    success=False,
                    message="Database operation failed",
                    device_code=(
                        failed_device.device_code if failed_device is not None else None
                    ),
                    device_version=(
                        failed_device.version if failed_device is not None else None
                    ),
                )
            )
    succeeded = sum(item.success for item in results)
    return BatchOperationResult(
        results=results,
        succeeded=succeeded,
        failed=len(results) - succeeded,
    )
