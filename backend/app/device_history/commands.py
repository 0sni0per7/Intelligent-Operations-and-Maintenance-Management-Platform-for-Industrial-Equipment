from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlmodel import Session, col, select

from app.device_history.builder import build_current_snapshot
from app.device_history.canonical import (
    SNAPSHOT_SCHEMA_VERSION,
    compute_snapshot_changes,
    snapshot_sha256,
)
from app.device_history.models import (
    DeviceHistoryActorType,
    DeviceHistoryChange,
    DeviceHistoryEvidenceLink,
    DeviceHistoryEvidenceType,
    DeviceHistoryOperationType,
    DeviceHistoryRevision,
)
from app.models import Device, User


@dataclass(frozen=True)
class HistoryActor:
    actor_type: DeviceHistoryActorType
    actor_id: uuid.UUID | None
    display_name: str

    @classmethod
    def from_user(cls, user: User) -> HistoryActor:
        return cls(
            actor_type=DeviceHistoryActorType.USER,
            actor_id=user.id,
            display_name=user.full_name or str(user.email),
        )

    @classmethod
    def system(cls, display_name: str) -> HistoryActor:
        return cls(
            actor_type=DeviceHistoryActorType.SYSTEM,
            actor_id=None,
            display_name=display_name,
        )


def latest_device_history_revision(
    *,
    session: Session,
    device_id: uuid.UUID,
) -> DeviceHistoryRevision | None:
    return session.exec(
        select(DeviceHistoryRevision)
        .where(DeviceHistoryRevision.device_id == device_id)
        .order_by(col(DeviceHistoryRevision.revision_number).desc())
    ).first()


def append_device_history_revision(
    *,
    session: Session,
    device: Device,
    operation_type: DeviceHistoryOperationType,
    actor: HistoryActor,
    occurred_at: datetime,
    reason: str | None = None,
    evidence_type: DeviceHistoryEvidenceType | None = None,
    evidence_id: uuid.UUID | None = None,
) -> DeviceHistoryRevision:
    previous = latest_device_history_revision(session=session, device_id=device.id)
    snapshot = build_current_snapshot(session=session, device=device)
    initial = operation_type in {
        DeviceHistoryOperationType.MIGRATION_BASELINE,
        DeviceHistoryOperationType.DEVICE_CREATED,
    }
    changes = compute_snapshot_changes(
        previous.snapshot if previous is not None else None,
        snapshot,
        initial=initial,
    )
    revision = DeviceHistoryRevision(
        device_id=device.id,
        revision_number=(previous.revision_number + 1) if previous is not None else 1,
        device_version_after=device.version,
        operation_type=operation_type.value,
        snapshot_schema_version=SNAPSHOT_SCHEMA_VERSION,
        actor_type=actor.actor_type.value,
        actor_id=actor.actor_id,
        actor_display_name=actor.display_name,
        occurred_at=occurred_at,
        reason=reason,
        snapshot=snapshot,
        snapshot_sha256=snapshot_sha256(snapshot),
    )
    session.add(revision)
    session.flush()
    for position, change in enumerate(changes, start=1):
        session.add(
            DeviceHistoryChange(
                revision_id=revision.id,
                field_path=change.field_path,
                change_type=change.change_type,
                before_value=change.before_value,
                after_value=change.after_value,
                position=position,
            )
        )
    if evidence_type is not None or evidence_id is not None:
        if evidence_type is None or evidence_id is None:
            raise ValueError("evidence_type and evidence_id must be provided together")
        session.add(
            DeviceHistoryEvidenceLink(
                revision_id=revision.id,
                evidence_type=evidence_type.value,
                evidence_id=evidence_id,
                linked_at=occurred_at,
            )
        )
    session.flush()
    return revision
