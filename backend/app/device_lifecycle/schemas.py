import uuid
from dataclasses import dataclass
from datetime import datetime

from pydantic import Field, field_validator
from sqlmodel import SQLModel
from sqlmodel._compat import SQLModelConfig

from app.device_lifecycle.models import DeviceDeletionCycle, DeviceDeletionReason
from app.models import Device, DevicePublic, DeviceStatus


class DeviceSoftDeleteRequest(SQLModel):
    model_config = SQLModelConfig(extra="forbid")

    reason_code: DeviceDeletionReason
    reason_note: str | None = Field(default=None, max_length=2000)
    expected_version: int = Field(ge=1)
    idempotency_key: str = Field(min_length=8, max_length=128)


class DeviceRestoreRequest(SQLModel):
    model_config = SQLModelConfig(extra="forbid")

    expected_version: int = Field(ge=1)
    idempotency_key: str = Field(min_length=8, max_length=128)


class DeviceRetentionUpdateRequest(SQLModel):
    model_config = SQLModelConfig(extra="forbid")

    retention_expires_at: datetime
    change_reason: str = Field(min_length=1, max_length=1000)
    expected_version: int = Field(ge=1)
    idempotency_key: str = Field(min_length=8, max_length=128)

    @field_validator("change_reason", mode="before")
    @classmethod
    def normalize_change_reason(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class DeviceDeletionReasonCorrectionRequest(SQLModel):
    model_config = SQLModelConfig(extra="forbid")

    corrected_reason_code: DeviceDeletionReason
    correction_note: str = Field(min_length=1, max_length=1000)
    expected_version: int = Field(ge=1)
    idempotency_key: str = Field(min_length=8, max_length=128)

    @field_validator("correction_note", mode="before")
    @classmethod
    def normalize_correction_note(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class DeviceStatusTransitionRequest(SQLModel):
    model_config = SQLModelConfig(extra="forbid")

    target_status: DeviceStatus
    reason: str = Field(default="", max_length=1000)
    expected_version: int = Field(ge=1)
    idempotency_key: str = Field(min_length=8, max_length=128)

    @field_validator("reason", mode="before")
    @classmethod
    def normalize_reason(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class BatchDeleteItem(DeviceSoftDeleteRequest):
    device_id: uuid.UUID


class BatchDeleteRequest(SQLModel):
    model_config = SQLModelConfig(extra="forbid")

    items: list[BatchDeleteItem] = Field(min_length=1, max_length=100)


class BatchRestoreItem(DeviceRestoreRequest):
    device_id: uuid.UUID


class BatchRestoreRequest(SQLModel):
    model_config = SQLModelConfig(extra="forbid")

    items: list[BatchRestoreItem] = Field(min_length=1, max_length=100)


class DeviceDeletionCyclePublic(SQLModel):
    id: uuid.UUID
    device_id: uuid.UUID
    cycle_number: int
    reason_code: DeviceDeletionReason
    reason_note: str | None
    deleted_at: datetime
    retention_expires_at: datetime
    restored_at: datetime | None
    closed_at: datetime | None
    device_version: int


class RecycleBinItemPublic(SQLModel):
    device: DevicePublic
    deletion_cycle: DeviceDeletionCyclePublic


class RecycleBinPublic(SQLModel):
    data: list[RecycleBinItemPublic]
    count: int


class BatchOperationItemResult(SQLModel):
    device_id: uuid.UUID
    success: bool
    message: str
    device_code: str | None = None
    device_version: int | None = None


class BatchOperationResult(SQLModel):
    results: list[BatchOperationItemResult]
    succeeded: int
    failed: int


@dataclass(frozen=True)
class DeviceDeletionCommandResult:
    device: Device
    deletion_cycle: DeviceDeletionCycle


def to_deletion_cycle_public(
    result: DeviceDeletionCommandResult,
) -> DeviceDeletionCyclePublic:
    cycle = result.deletion_cycle
    return DeviceDeletionCyclePublic(
        id=cycle.id,
        device_id=cycle.device_id,
        cycle_number=cycle.cycle_number,
        reason_code=DeviceDeletionReason(cycle.reason_code),
        reason_note=cycle.reason_note,
        deleted_at=cycle.deleted_at,
        retention_expires_at=cycle.retention_expires_at,
        restored_at=cycle.restored_at,
        closed_at=cycle.closed_at,
        device_version=result.device.version,
    )
