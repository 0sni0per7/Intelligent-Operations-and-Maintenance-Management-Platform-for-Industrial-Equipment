from __future__ import annotations

import base64
import hashlib
import hmac
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy import and_, exists, or_, true
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import Session, col, select

from app.core.config import settings
from app.device_history.canonical import (
    ALLOWED_CHANGED_FIELDS,
    verify_snapshot_sha256,
)
from app.device_history.models import (
    DeviceHistoryActorType,
    DeviceHistoryChange,
    DeviceHistoryEvidenceLink,
    DeviceHistoryEvidenceType,
    DeviceHistoryRevision,
)
from app.device_history.schemas import (
    HISTORY_SCHEMA_VERSION,
    DeviceHistoryActorPublic,
    DeviceHistoryChangePublic,
    DeviceHistoryEntrySummary,
    DeviceHistoryEvidenceDetail,
    DeviceHistoryEvidenceLinkPublic,
    DeviceHistoryListPublic,
    DeviceHistoryRevisionDetail,
)
from app.device_lifecycle.models import (
    DeviceDeletionCycle,
    DeviceDeletionEvent,
    DeviceStatusEvent,
)
from app.models import Device, User

REVISION_RANK = 3
STATUS_EVIDENCE_RANK = 2
DELETION_EVIDENCE_RANK = 1


def _condition(value: Any) -> ColumnElement[bool]:
    return cast(ColumnElement[bool], value)


class DeviceHistoryNotFound(Exception):
    pass


class DeviceHistoryForbidden(Exception):
    pass


class DeviceHistoryQueryError(Exception):
    pass


class DeviceHistoryIntegrityError(Exception):
    pass


@dataclass(frozen=True)
class HistoryCursor:
    device_id: uuid.UUID
    occurred_at: datetime
    rank: int
    entry_id: uuid.UUID
    filter_hash: str


def validate_history_filters(
    *,
    occurred_from: datetime | None,
    occurred_to: datetime | None,
    changed_field: str | None,
) -> None:
    for value in (occurred_from, occurred_to):
        if value is not None and value.tzinfo is None:
            raise DeviceHistoryQueryError(
                "History time filters must include a timezone"
            )
    if (
        occurred_from is not None
        and occurred_to is not None
        and occurred_from >= occurred_to
    ):
        raise DeviceHistoryQueryError("occurred_from must be earlier than occurred_to")
    if changed_field is not None and changed_field not in ALLOWED_CHANGED_FIELDS:
        raise DeviceHistoryQueryError("Unsupported changed_field")


def _filter_hash(
    *,
    occurred_from: datetime | None,
    occurred_to: datetime | None,
    changed_field: str | None,
) -> str:
    payload = {
        "occurred_from": occurred_from.astimezone(UTC).isoformat()
        if occurred_from
        else None,
        "occurred_to": occurred_to.astimezone(UTC).isoformat() if occurred_to else None,
        "changed_field": changed_field,
    }
    return hashlib.sha256(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    ).hexdigest()


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def encode_history_cursor(
    *,
    device_id: uuid.UUID,
    occurred_at: datetime,
    rank: int,
    entry_id: uuid.UUID,
    occurred_from: datetime | None,
    occurred_to: datetime | None,
    changed_field: str | None,
) -> str:
    payload = {
        "device_id": str(device_id),
        "occurred_at": occurred_at.astimezone(UTC).isoformat(),
        "rank": rank,
        "entry_id": str(entry_id),
        "filter_hash": _filter_hash(
            occurred_from=occurred_from,
            occurred_to=occurred_to,
            changed_field=changed_field,
        ),
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    signature = hmac.new(
        settings.SECRET_KEY.encode("utf-8"), raw, hashlib.sha256
    ).digest()[:16]
    return f"{_b64encode(raw)}.{_b64encode(signature)}"


def decode_history_cursor(
    *,
    token: str,
    device_id: uuid.UUID,
    occurred_from: datetime | None,
    occurred_to: datetime | None,
    changed_field: str | None,
) -> HistoryCursor:
    try:
        raw_part, signature_part = token.split(".", 1)
        raw = _b64decode(raw_part)
        signature = _b64decode(signature_part)
        expected = hmac.new(
            settings.SECRET_KEY.encode("utf-8"), raw, hashlib.sha256
        ).digest()[:16]
        if not hmac.compare_digest(signature, expected):
            raise ValueError("Invalid cursor signature")
        payload = json.loads(raw.decode("utf-8"))
        cursor = HistoryCursor(
            device_id=uuid.UUID(payload["device_id"]),
            occurred_at=datetime.fromisoformat(payload["occurred_at"]),
            rank=int(payload["rank"]),
            entry_id=uuid.UUID(payload["entry_id"]),
            filter_hash=str(payload["filter_hash"]),
        )
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise DeviceHistoryQueryError("Invalid history cursor") from exc
    expected_filter_hash = _filter_hash(
        occurred_from=occurred_from,
        occurred_to=occurred_to,
        changed_field=changed_field,
    )
    if cursor.device_id != device_id or cursor.filter_hash != expected_filter_hash:
        raise DeviceHistoryQueryError("History cursor does not match this query")
    return cursor


def _keyset_condition(
    *,
    time_col: Any,
    id_col: Any,
    source_rank: int,
    cursor: HistoryCursor | None,
) -> ColumnElement[bool]:
    if cursor is None:
        return true()
    if source_rank < cursor.rank:
        return _condition(time_col <= cursor.occurred_at)
    elif source_rank > cursor.rank:
        return _condition(time_col < cursor.occurred_at)
    else:
        return _condition(
            or_(
                time_col < cursor.occurred_at,
                and_(time_col == cursor.occurred_at, id_col < cursor.entry_id),
            )
        )


def _time_conditions(
    time_col: Any,
    occurred_from: datetime | None,
    occurred_to: datetime | None,
) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = []
    if occurred_from is not None:
        conditions.append(time_col >= occurred_from)
    if occurred_to is not None:
        conditions.append(time_col < occurred_to)
    return conditions


def require_history_device(
    *,
    session: Session,
    device_id: uuid.UUID,
    current_user: User,
) -> Device:
    device = session.get(Device, device_id)
    if device is None:
        raise DeviceHistoryNotFound()
    recycled = session.exec(
        select(DeviceDeletionCycle.id).where(
            DeviceDeletionCycle.device_id == device_id,
            col(DeviceDeletionCycle.closed_at).is_(None),
        )
    ).first()
    if recycled is not None and not current_user.is_superuser:
        raise DeviceHistoryForbidden()
    return device


def _revision_changed_fields(
    session: Session,
    revision_ids: list[uuid.UUID],
) -> dict[uuid.UUID, list[str]]:
    if not revision_ids:
        return {}
    changes = session.exec(
        select(DeviceHistoryChange)
        .where(col(DeviceHistoryChange.revision_id).in_(revision_ids))
        .order_by(col(DeviceHistoryChange.position))
    ).all()
    grouped: dict[uuid.UUID, list[str]] = {
        revision_id: [] for revision_id in revision_ids
    }
    for change in changes:
        grouped[change.revision_id].append(change.field_path)
    return grouped


def _revision_summary(
    revision: DeviceHistoryRevision,
    changed_fields: list[str],
) -> DeviceHistoryEntrySummary:
    return DeviceHistoryEntrySummary(
        entry_id=revision.id,
        entry_kind="revision",
        has_full_snapshot=True,
        occurred_at=revision.occurred_at,
        operation_type=revision.operation_type,
        device_version_after=revision.device_version_after,
        actor=DeviceHistoryActorPublic(
            actor_type=DeviceHistoryActorType(revision.actor_type),
            actor_id=revision.actor_id,
            display_name=revision.actor_display_name or "",
        ),
        reason=revision.reason,
        changed_fields=changed_fields,
        revision_number=revision.revision_number,
        snapshot_schema_version=revision.snapshot_schema_version,
        snapshot_sha256=revision.snapshot_sha256,
    )


def _status_summary(event: DeviceStatusEvent) -> DeviceHistoryEntrySummary:
    return DeviceHistoryEntrySummary(
        entry_id=event.id,
        entry_kind="evidence",
        has_full_snapshot=False,
        occurred_at=event.occurred_at,
        operation_type="status_changed",
        device_version_after=event.version_after,
        actor=DeviceHistoryActorPublic(
            actor_type=DeviceHistoryActorType.USER,
            actor_id=event.actor_id,
            display_name=event.actor_snapshot,
        ),
        reason=event.reason,
        evidence_type=DeviceHistoryEvidenceType.STATUS_EVENT,
    )


def _deletion_operation_type(event: DeviceDeletionEvent) -> str:
    return {
        "deleted": "device_soft_deleted",
        "restored": "device_restored",
        "reason_corrected": "deletion_reason_corrected",
        "retention_adjusted": "deletion_retention_adjusted",
    }[event.event_type]


def _deletion_summary(event: DeviceDeletionEvent) -> DeviceHistoryEntrySummary:
    return DeviceHistoryEntrySummary(
        entry_id=event.id,
        entry_kind="evidence",
        has_full_snapshot=False,
        occurred_at=event.created_at,
        operation_type=_deletion_operation_type(event),
        device_version_after=event.device_version_before + 1,
        actor=DeviceHistoryActorPublic(
            actor_type=DeviceHistoryActorType.USER,
            actor_id=event.actor_id,
            display_name=event.actor_snapshot,
        ),
        reason=event.note or event.new_reason_code or event.previous_reason_code,
        evidence_type=DeviceHistoryEvidenceType.DELETION_EVENT,
    )


def list_device_history(
    *,
    session: Session,
    device_id: uuid.UUID,
    limit: int,
    cursor_token: str | None,
    occurred_from: datetime | None,
    occurred_to: datetime | None,
    changed_field: str | None,
) -> DeviceHistoryListPublic:
    validate_history_filters(
        occurred_from=occurred_from,
        occurred_to=occurred_to,
        changed_field=changed_field,
    )
    cursor = (
        decode_history_cursor(
            token=cursor_token,
            device_id=device_id,
            occurred_from=occurred_from,
            occurred_to=occurred_to,
            changed_field=changed_field,
        )
        if cursor_token is not None
        else None
    )
    source_limit = limit + 1

    revision_conditions: list[ColumnElement[bool]] = [
        _condition(DeviceHistoryRevision.device_id == device_id)
    ]
    revision_conditions.extend(
        _time_conditions(DeviceHistoryRevision.occurred_at, occurred_from, occurred_to)
    )
    revision_conditions.append(
        _keyset_condition(
            time_col=DeviceHistoryRevision.occurred_at,
            id_col=DeviceHistoryRevision.id,
            source_rank=REVISION_RANK,
            cursor=cursor,
        )
    )
    if changed_field is not None:
        revision_conditions.append(
            exists(
                select(DeviceHistoryChange.id).where(
                    DeviceHistoryChange.revision_id == DeviceHistoryRevision.id,
                    DeviceHistoryChange.field_path == changed_field,
                )
            )
        )
    revisions = session.exec(
        select(DeviceHistoryRevision)
        .where(*revision_conditions)
        .order_by(
            col(DeviceHistoryRevision.occurred_at).desc(),
            col(DeviceHistoryRevision.id).desc(),
        )
        .limit(source_limit)
    ).all()

    status_evidence: list[DeviceStatusEvent] = []
    deletion_evidence: list[DeviceDeletionEvent] = []
    if changed_field is None:
        status_conditions: list[ColumnElement[bool]] = [
            _condition(DeviceStatusEvent.device_id == device_id)
        ]
        status_conditions.extend(
            _time_conditions(DeviceStatusEvent.occurred_at, occurred_from, occurred_to)
        )
        status_conditions.append(
            _keyset_condition(
                time_col=DeviceStatusEvent.occurred_at,
                id_col=DeviceStatusEvent.id,
                source_rank=STATUS_EVIDENCE_RANK,
                cursor=cursor,
            )
        )
        status_conditions.append(
            ~exists(
                select(DeviceHistoryEvidenceLink.id).where(
                    DeviceHistoryEvidenceLink.evidence_type
                    == DeviceHistoryEvidenceType.STATUS_EVENT.value,
                    DeviceHistoryEvidenceLink.evidence_id == DeviceStatusEvent.id,
                )
            )
        )
        status_evidence = list(
            session.exec(
                select(DeviceStatusEvent)
                .where(*status_conditions)
                .order_by(
                    col(DeviceStatusEvent.occurred_at).desc(),
                    col(DeviceStatusEvent.id).desc(),
                )
                .limit(source_limit)
            ).all()
        )

        deletion_conditions: list[ColumnElement[bool]] = [
            _condition(DeviceDeletionEvent.device_id == device_id)
        ]
        deletion_conditions.extend(
            _time_conditions(DeviceDeletionEvent.created_at, occurred_from, occurred_to)
        )
        deletion_conditions.append(
            _keyset_condition(
                time_col=DeviceDeletionEvent.created_at,
                id_col=DeviceDeletionEvent.id,
                source_rank=DELETION_EVIDENCE_RANK,
                cursor=cursor,
            )
        )
        deletion_conditions.append(
            ~exists(
                select(DeviceHistoryEvidenceLink.id).where(
                    DeviceHistoryEvidenceLink.evidence_type
                    == DeviceHistoryEvidenceType.DELETION_EVENT.value,
                    DeviceHistoryEvidenceLink.evidence_id == DeviceDeletionEvent.id,
                )
            )
        )
        deletion_evidence = list(
            session.exec(
                select(DeviceDeletionEvent)
                .where(*deletion_conditions)
                .order_by(
                    col(DeviceDeletionEvent.created_at).desc(),
                    col(DeviceDeletionEvent.id).desc(),
                )
                .limit(source_limit)
            ).all()
        )

    changed = _revision_changed_fields(
        session,
        [revision.id for revision in revisions],
    )
    ranked: list[tuple[datetime, int, uuid.UUID, DeviceHistoryEntrySummary]] = []
    for revision in revisions:
        ranked.append(
            (
                revision.occurred_at,
                REVISION_RANK,
                revision.id,
                _revision_summary(revision, changed.get(revision.id, [])),
            )
        )
    for status_item in status_evidence:
        ranked.append(
            (
                status_item.occurred_at,
                STATUS_EVIDENCE_RANK,
                status_item.id,
                _status_summary(status_item),
            )
        )
    for deletion_item in deletion_evidence:
        ranked.append(
            (
                deletion_item.created_at,
                DELETION_EVIDENCE_RANK,
                deletion_item.id,
                _deletion_summary(deletion_item),
            )
        )
    ranked.sort(key=lambda item: (item[0], item[1], str(item[2])), reverse=True)

    has_more = len(ranked) > limit
    page = ranked[:limit]
    next_cursor = None
    if has_more and page:
        last_time, last_rank, last_id, _ = page[-1]
        next_cursor = encode_history_cursor(
            device_id=device_id,
            occurred_at=last_time,
            rank=last_rank,
            entry_id=last_id,
            occurred_from=occurred_from,
            occurred_to=occurred_to,
            changed_field=changed_field,
        )
    return DeviceHistoryListPublic(
        history_schema_version=HISTORY_SCHEMA_VERSION,
        data=[item[3] for item in page],
        next_cursor=next_cursor,
    )


def get_device_history_detail(
    *,
    session: Session,
    device_id: uuid.UUID,
    entry_id: uuid.UUID,
) -> DeviceHistoryRevisionDetail | DeviceHistoryEvidenceDetail:
    revision = session.exec(
        select(DeviceHistoryRevision).where(
            DeviceHistoryRevision.id == entry_id,
            DeviceHistoryRevision.device_id == device_id,
        )
    ).first()
    if revision is not None:
        if not verify_snapshot_sha256(revision.snapshot, revision.snapshot_sha256):
            raise DeviceHistoryIntegrityError()
        changes = session.exec(
            select(DeviceHistoryChange)
            .where(DeviceHistoryChange.revision_id == revision.id)
            .order_by(col(DeviceHistoryChange.position))
        ).all()
        links = session.exec(
            select(DeviceHistoryEvidenceLink).where(
                DeviceHistoryEvidenceLink.revision_id == revision.id
            )
        ).all()
        summary = _revision_summary(revision, [change.field_path for change in changes])
        return DeviceHistoryRevisionDetail(
            **summary.model_dump(),
            snapshot=revision.snapshot,
            changes=[
                DeviceHistoryChangePublic(
                    field_path=change.field_path,
                    change_type=change.change_type,
                    before_value=change.before_value,
                    after_value=change.after_value,
                    position=change.position,
                )
                for change in changes
            ],
            evidence_links=[
                DeviceHistoryEvidenceLinkPublic(
                    evidence_type=DeviceHistoryEvidenceType(link.evidence_type),
                    evidence_id=link.evidence_id,
                )
                for link in links
            ],
        )

    status_event = session.exec(
        select(DeviceStatusEvent).where(
            DeviceStatusEvent.id == entry_id,
            DeviceStatusEvent.device_id == device_id,
        )
    ).first()
    if status_event is not None and not _evidence_is_linked(
        session,
        DeviceHistoryEvidenceType.STATUS_EVENT,
        status_event.id,
    ):
        summary = _status_summary(status_event)
        return DeviceHistoryEvidenceDetail(
            **summary.model_dump(),
            evidence={
                "event_type": "status_changed",
                "from_status": status_event.from_status,
                "to_status": status_event.to_status,
                "version_before": status_event.version_before,
                "version_after": status_event.version_after,
            },
        )

    deletion_event = session.exec(
        select(DeviceDeletionEvent).where(
            DeviceDeletionEvent.id == entry_id,
            DeviceDeletionEvent.device_id == device_id,
        )
    ).first()
    if deletion_event is not None and not _evidence_is_linked(
        session,
        DeviceHistoryEvidenceType.DELETION_EVENT,
        deletion_event.id,
    ):
        summary = _deletion_summary(deletion_event)
        return DeviceHistoryEvidenceDetail(
            **summary.model_dump(),
            evidence={
                "deletion_cycle_id": str(deletion_event.deletion_cycle_id),
                "event_type": deletion_event.event_type,
                "device_version_before": deletion_event.device_version_before,
                "device_version_after": deletion_event.device_version_before + 1,
                "previous_reason_code": deletion_event.previous_reason_code,
                "new_reason_code": deletion_event.new_reason_code,
                "previous_retention_expires_at": deletion_event.previous_retention_expires_at,
                "new_retention_expires_at": deletion_event.new_retention_expires_at,
                "note": deletion_event.note,
            },
        )
    raise DeviceHistoryNotFound()


def _evidence_is_linked(
    session: Session,
    evidence_type: DeviceHistoryEvidenceType,
    evidence_id: uuid.UUID,
) -> bool:
    return (
        session.exec(
            select(DeviceHistoryEvidenceLink.id).where(
                DeviceHistoryEvidenceLink.evidence_type == evidence_type.value,
                DeviceHistoryEvidenceLink.evidence_id == evidence_id,
            )
        ).first()
        is not None
    )
