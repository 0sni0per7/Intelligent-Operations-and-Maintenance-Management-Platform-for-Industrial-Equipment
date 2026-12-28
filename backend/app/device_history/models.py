import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Column,
    DateTime,
    Index,
    String,
    UniqueConstraint,
)
from sqlmodel import Field, SQLModel


class DeviceHistoryOperationType(StrEnum):
    MIGRATION_BASELINE = "migration_baseline"
    DEVICE_CREATED = "device_created"
    DEVICE_UPDATED = "device_updated"
    STATUS_CHANGED = "status_changed"
    DEVICE_SOFT_DELETED = "device_soft_deleted"
    DEVICE_RESTORED = "device_restored"
    DELETION_REASON_CORRECTED = "deletion_reason_corrected"
    DELETION_RETENTION_ADJUSTED = "deletion_retention_adjusted"


class DeviceHistoryActorType(StrEnum):
    USER = "user"
    SYSTEM = "system"


class DeviceHistoryChangeType(StrEnum):
    ADDED = "added"
    REMOVED = "removed"
    CHANGED = "changed"


class DeviceHistoryEvidenceType(StrEnum):
    STATUS_EVENT = "status_event"
    DELETION_EVENT = "deletion_event"


_OPERATION_VALUES = ", ".join(
    f"'{value.value}'" for value in DeviceHistoryOperationType
)
_ACTOR_TYPE_VALUES = ", ".join(f"'{value.value}'" for value in DeviceHistoryActorType)
_CHANGE_TYPE_VALUES = ", ".join(f"'{value.value}'" for value in DeviceHistoryChangeType)
_EVIDENCE_TYPE_VALUES = ", ".join(
    f"'{value.value}'" for value in DeviceHistoryEvidenceType
)


def get_history_datetime_utc() -> datetime:
    return datetime.now(UTC)


class DeviceHistoryRevision(SQLModel, table=True):
    __tablename__ = "device_history_revision"
    __table_args__ = (
        UniqueConstraint(
            "device_id",
            "revision_number",
            name="uq_device_history_revision_number",
        ),
        UniqueConstraint(
            "device_id",
            "device_version_after",
            name="uq_device_history_revision_device_version",
        ),
        CheckConstraint(
            f"operation_type IN ({_OPERATION_VALUES})",
            name="ck_device_history_revision_operation",
        ),
        CheckConstraint(
            "revision_number > 0",
            name="ck_device_history_revision_number",
        ),
        CheckConstraint(
            "device_version_after > 0",
            name="ck_device_history_revision_device_version",
        ),
        CheckConstraint(
            "snapshot_schema_version > 0",
            name="ck_device_history_revision_schema",
        ),
        CheckConstraint(
            f"actor_type IN ({_ACTOR_TYPE_VALUES})",
            name="ck_device_history_revision_actor_type",
        ),
        CheckConstraint(
            "length(snapshot_sha256) = 64",
            name="ck_device_history_revision_sha256",
        ),
        Index("ix_device_history_revision_device_time", "device_id", "occurred_at"),
        Index(
            "ix_device_history_revision_device_operation", "device_id", "operation_type"
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    device_id: uuid.UUID
    revision_number: int = Field(ge=1)
    device_version_after: int = Field(ge=1)
    operation_type: str = Field(sa_type=String(40))
    snapshot_schema_version: int = Field(ge=1)
    actor_type: str = Field(sa_type=String(16))
    actor_id: uuid.UUID | None = None
    actor_display_name: str | None = Field(default=None, max_length=255)
    occurred_at: datetime = Field(sa_type=DateTime(timezone=True))
    reason: str | None = Field(default=None, max_length=2000)
    snapshot: dict[str, Any] = Field(sa_column=Column(JSON, nullable=False))
    snapshot_sha256: str = Field(max_length=64)
    created_at: datetime = Field(
        default_factory=get_history_datetime_utc,
        sa_type=DateTime(timezone=True),
    )


class DeviceHistoryChange(SQLModel, table=True):
    __tablename__ = "device_history_change"
    __table_args__ = (
        UniqueConstraint(
            "revision_id",
            "field_path",
            name="uq_device_history_change_field",
        ),
        CheckConstraint(
            f"change_type IN ({_CHANGE_TYPE_VALUES})",
            name="ck_device_history_change_type",
        ),
        CheckConstraint(
            "position > 0",
            name="ck_device_history_change_position",
        ),
        Index("ix_device_history_change_revision", "revision_id"),
        Index("ix_device_history_change_field", "field_path"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    revision_id: uuid.UUID = Field(
        foreign_key="device_history_revision.id",
        ondelete="RESTRICT",
    )
    field_path: str = Field(max_length=128)
    change_type: str = Field(sa_type=String(16))
    before_value: Any | None = Field(
        default=None,
        sa_column=Column(JSON, nullable=True),
    )
    after_value: Any | None = Field(
        default=None,
        sa_column=Column(JSON, nullable=True),
    )
    position: int = Field(ge=1)


class DeviceHistoryEvidenceLink(SQLModel, table=True):
    __tablename__ = "device_history_evidence_link"
    __table_args__ = (
        UniqueConstraint(
            "revision_id",
            "evidence_type",
            "evidence_id",
            name="uq_device_history_evidence_link",
        ),
        CheckConstraint(
            f"evidence_type IN ({_EVIDENCE_TYPE_VALUES})",
            name="ck_device_history_evidence_type",
        ),
        Index("ix_device_history_evidence_target", "evidence_type", "evidence_id"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    revision_id: uuid.UUID = Field(
        foreign_key="device_history_revision.id",
        ondelete="RESTRICT",
    )
    evidence_type: str = Field(sa_type=String(32))
    evidence_id: uuid.UUID
    linked_at: datetime = Field(
        default_factory=get_history_datetime_utc,
        sa_type=DateTime(timezone=True),
    )
