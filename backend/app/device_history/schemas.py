import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.device_history.models import (
    DeviceHistoryActorType,
    DeviceHistoryEvidenceType,
)

HISTORY_SCHEMA_VERSION = 1


class DeviceHistoryActorPublic(BaseModel):
    actor_type: DeviceHistoryActorType
    actor_id: uuid.UUID | None
    display_name: str


class DeviceHistoryEntrySummary(BaseModel):
    entry_id: uuid.UUID
    entry_kind: Literal["revision", "evidence"]
    has_full_snapshot: bool
    occurred_at: datetime
    operation_type: str
    device_version_after: int
    actor: DeviceHistoryActorPublic
    reason: str | None = None
    changed_fields: list[str] = Field(default_factory=list)
    revision_number: int | None = None
    snapshot_schema_version: int | None = None
    snapshot_sha256: str | None = None
    evidence_type: DeviceHistoryEvidenceType | None = None


class DeviceHistoryListPublic(BaseModel):
    history_schema_version: int = HISTORY_SCHEMA_VERSION
    data: list[DeviceHistoryEntrySummary]
    next_cursor: str | None = None


class DeviceHistoryChangePublic(BaseModel):
    field_path: str
    change_type: str
    before_value: Any | None
    after_value: Any | None
    position: int


class DeviceHistoryEvidenceLinkPublic(BaseModel):
    evidence_type: DeviceHistoryEvidenceType
    evidence_id: uuid.UUID


class DeviceHistoryRevisionDetail(DeviceHistoryEntrySummary):
    entry_kind: Literal["revision"] = "revision"
    has_full_snapshot: Literal[True] = True
    snapshot: dict[str, Any]
    changes: list[DeviceHistoryChangePublic]
    evidence_links: list[DeviceHistoryEvidenceLinkPublic]


class DeviceHistoryEvidenceDetail(DeviceHistoryEntrySummary):
    entry_kind: Literal["evidence"] = "evidence"
    has_full_snapshot: Literal[False] = False
    evidence_type: DeviceHistoryEvidenceType
    evidence: dict[str, Any]


DeviceHistoryDetailPublic = DeviceHistoryRevisionDetail | DeviceHistoryEvidenceDetail
