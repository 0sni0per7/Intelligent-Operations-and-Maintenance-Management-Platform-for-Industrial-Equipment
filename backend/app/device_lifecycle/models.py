import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, Index, String, UniqueConstraint, text
from sqlmodel import Field, SQLModel


class DeviceDeletionReason(StrEnum):
    SCRAPPED = "scrapped"
    ELIMINATED = "eliminated"
    DEACTIVATED = "deactivated"
    DUPLICATE_ENTRY = "duplicate_entry"
    DATA_ERROR = "data_error"
    OTHER = "other"


class DeviceDeletionEventType(StrEnum):
    DELETED = "deleted"
    REASON_CORRECTED = "reason_corrected"
    RETENTION_ADJUSTED = "retention_adjusted"
    RESTORED = "restored"


_DELETION_REASON_VALUES = ", ".join(
    f"'{reason.value}'" for reason in DeviceDeletionReason
)
_DELETION_EVENT_TYPE_VALUES = ", ".join(
    f"'{event_type.value}'" for event_type in DeviceDeletionEventType
)
_DEVICE_STATUS_VALUES = (
    "'in_service', 'idle', 'maintenance', 'out_of_service', 'retired', 'scrapped'"
)


class DeviceDeletionCycle(SQLModel, table=True):
    __tablename__ = "device_deletion_cycle"
    __table_args__ = (
        UniqueConstraint(
            "device_id",
            "cycle_number",
            name="uq_device_deletion_cycle_device_number",
        ),
        CheckConstraint(
            f"reason_code IN ({_DELETION_REASON_VALUES})",
            name="ck_device_deletion_cycle_reason",
        ),
        CheckConstraint(
            "retention_expires_at > deleted_at",
            name="ck_device_deletion_cycle_retention",
        ),
        CheckConstraint(
            "reason_code <> 'other' OR "
            "(reason_note IS NOT NULL AND btrim(reason_note) <> '')",
            name="ck_device_deletion_cycle_other_note",
        ),
        Index(
            "ix_device_deletion_cycle_device_id",
            "device_id",
        ),
        Index(
            "uq_device_deletion_cycle_active",
            "device_id",
            unique=True,
            postgresql_where=text("closed_at IS NULL"),
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    device_id: uuid.UUID
    cycle_number: int = Field(ge=1)
    deleted_at: datetime = Field(sa_type=DateTime(timezone=True))
    deleted_by_id: uuid.UUID
    deleted_by_snapshot: str = Field(max_length=255)
    reason_code: str = Field(sa_type=String(32))
    reason_note: str | None = Field(default=None, max_length=2000)
    retention_expires_at: datetime = Field(sa_type=DateTime(timezone=True))
    restored_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),
    )
    closed_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),
    )
    version: int = Field(default=1, ge=1, sa_column_kwargs={"server_default": "1"})


class DeviceDeletionEvent(SQLModel, table=True):
    __tablename__ = "device_deletion_event"
    __table_args__ = (
        CheckConstraint(
            f"event_type IN ({_DELETION_EVENT_TYPE_VALUES})",
            name="ck_device_deletion_event_type",
        ),
        Index("ix_device_deletion_event_device_id", "device_id"),
        Index(
            "ix_device_deletion_event_cycle_id",
            "deletion_cycle_id",
        ),
        Index(
            "uq_device_deletion_event_idempotency_key",
            "idempotency_key",
            unique=True,
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    deletion_cycle_id: uuid.UUID = Field(
        foreign_key="device_deletion_cycle.id",
        ondelete="RESTRICT",
    )
    device_id: uuid.UUID
    device_version_before: int = Field(ge=1)
    event_type: str = Field(sa_type=String(32))
    previous_reason_code: str | None = Field(
        default=None,
        sa_type=String(32),
    )
    new_reason_code: str | None = Field(default=None, sa_type=String(32))
    previous_retention_expires_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),
    )
    new_retention_expires_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),
    )
    note: str | None = Field(default=None, max_length=2000)
    actor_id: uuid.UUID
    actor_snapshot: str = Field(max_length=255)
    created_at: datetime = Field(sa_type=DateTime(timezone=True))
    idempotency_key: str = Field(max_length=128)


class DeviceStatusEvent(SQLModel, table=True):
    __tablename__ = "device_status_event"
    __table_args__ = (
        CheckConstraint(
            f"from_status IS NULL OR from_status IN ({_DEVICE_STATUS_VALUES})",
            name="ck_device_status_event_from_status",
        ),
        CheckConstraint(
            f"to_status IN ({_DEVICE_STATUS_VALUES})",
            name="ck_device_status_event_to_status",
        ),
        CheckConstraint(
            "version_after = version_before + 1",
            name="ck_device_status_event_version",
        ),
        Index("ix_device_status_event_device_id", "device_id"),
        Index(
            "uq_device_status_event_idempotency_key",
            "idempotency_key",
            unique=True,
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    device_id: uuid.UUID
    from_status: str | None = Field(default=None, sa_type=String(20))
    to_status: str = Field(sa_type=String(20))
    reason: str = Field(max_length=1000)
    actor_id: uuid.UUID
    actor_snapshot: str = Field(max_length=255)
    version_before: int = Field(ge=0)
    version_after: int = Field(ge=1)
    occurred_at: datetime = Field(sa_type=DateTime(timezone=True))
    idempotency_key: str = Field(max_length=128)
