import uuid
from dataclasses import dataclass

from sqlalchemy import func
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import Session, col, select

from app.device_lifecycle.models import DeviceDeletionCycle, DeviceDeletionReason
from app.models import Device, normalize_device_code


@dataclass(frozen=True)
class RecycleBinEntry:
    device: Device
    deletion_cycle: DeviceDeletionCycle


def get_active_device(
    *,
    session: Session,
    device_id: uuid.UUID,
) -> Device | None:
    active_cycle_exists = (
        select(DeviceDeletionCycle.id)
        .where(
            DeviceDeletionCycle.device_id == Device.id,
            col(DeviceDeletionCycle.closed_at).is_(None),
        )
        .exists()
    )
    return session.exec(
        select(Device).where(
            Device.id == device_id,
            ~active_cycle_exists,
        )
    ).first()


def list_recycle_bin(
    *,
    session: Session,
    skip: int = 0,
    limit: int = 100,
    device_code: str | None = None,
    reason_code: DeviceDeletionReason | None = None,
) -> tuple[list[RecycleBinEntry], int]:
    statement = select(Device, DeviceDeletionCycle).join(
        DeviceDeletionCycle,
        col(DeviceDeletionCycle.device_id) == col(Device.id),
    )
    count_statement = (
        select(func.count())
        .select_from(Device)
        .join(
            DeviceDeletionCycle,
            col(DeviceDeletionCycle.device_id) == col(Device.id),
        )
    )
    conditions: list[ColumnElement[bool]] = [
        col(DeviceDeletionCycle.closed_at).is_(None)
    ]
    if device_code is not None:
        conditions.append(
            col(Device.device_code) == normalize_device_code(device_code)
        )
    if reason_code is not None:
        conditions.append(
            col(DeviceDeletionCycle.reason_code) == reason_code.value
        )

    for condition in conditions:
        statement = statement.where(condition)
        count_statement = count_statement.where(condition)

    rows = session.exec(
        statement.order_by(col(DeviceDeletionCycle.deleted_at).desc())
        .offset(skip)
        .limit(limit)
    ).all()
    count = session.exec(count_statement).one()
    return [
        RecycleBinEntry(device=device, deletion_cycle=cycle)
        for device, cycle in rows
    ], count
