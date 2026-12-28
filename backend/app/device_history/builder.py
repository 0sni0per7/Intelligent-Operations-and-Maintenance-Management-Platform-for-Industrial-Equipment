from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlmodel import Session, col, select

from app.device_history.canonical import SNAPSHOT_SCHEMA_VERSION, canonicalize_snapshot
from app.device_lifecycle.models import DeviceDeletionCycle
from app.models import Device, DeviceCategory, DeviceCategoryLink, DeviceStatus, User


def canonical_utc_datetime(value: datetime, *, field_name: str) -> str:
    if value.tzinfo is None:
        raise ValueError(f"{field_name} must be timezone-aware")
    return (
        value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")
    )


def canonical_date(value: date | None) -> str | None:
    return value.isoformat() if value is not None else None


def _responsible_user_snapshot(
    device: Device, session: Session
) -> dict[str, Any] | None:
    if device.responsible_user_id is None:
        return None
    user = session.get(User, device.responsible_user_id)
    display_name = (user.full_name or str(user.email)) if user is not None else None
    return {
        "id": str(device.responsible_user_id),
        "display_name": display_name,
    }


def _category_snapshots(device: Device, session: Session) -> list[dict[str, Any]]:
    categories = session.exec(
        select(DeviceCategory)
        .join(
            DeviceCategoryLink,
            col(DeviceCategoryLink.category_id) == col(DeviceCategory.id),
        )
        .where(col(DeviceCategoryLink.device_id) == device.id)
        .order_by(col(DeviceCategory.id))
    ).all()
    return [
        {
            "id": str(category.id),
            "name": category.name,
            "description": category.description,
        }
        for category in categories
    ]


def _deletion_state(device: Device, session: Session) -> dict[str, Any] | None:
    cycle = session.exec(
        select(DeviceDeletionCycle).where(
            col(DeviceDeletionCycle.device_id) == device.id,
            col(DeviceDeletionCycle.closed_at).is_(None),
        )
    ).first()
    if cycle is None:
        return None
    return {
        "cycle_number": cycle.cycle_number,
        "reason_code": cycle.reason_code,
        "reason_note": cycle.reason_note,
        "deleted_at": canonical_utc_datetime(
            cycle.deleted_at,
            field_name="deletion_state.deleted_at",
        ),
        "retention_expires_at": canonical_utc_datetime(
            cycle.retention_expires_at,
            field_name="deletion_state.retention_expires_at",
        ),
        "version": cycle.version,
    }


def build_current_snapshot(*, session: Session, device: Device) -> dict[str, Any]:
    status = (
        device.status.value
        if isinstance(device.status, DeviceStatus)
        else str(device.status)
    )
    snapshot = {
        "snapshot_schema_version": SNAPSHOT_SCHEMA_VERSION,
        "device_id": str(device.id),
        "device_version": device.version,
        "device_code": device.device_code,
        "name": device.name,
        "model": device.model,
        "manufacturer": device.manufacturer,
        "location": device.location,
        "purchase_date": canonical_date(device.purchase_date),
        "commissioned_at": canonical_date(device.commissioned_at),
        "notes": device.notes,
        "status": status,
        "created_at": canonical_utc_datetime(
            device.created_at, field_name="created_at"
        ),
        "responsible_user": _responsible_user_snapshot(device, session),
        "categories": _category_snapshots(device, session),
        "deletion_state": _deletion_state(device, session),
    }
    return canonicalize_snapshot(snapshot)


def device_id_from_snapshot(snapshot: dict[str, Any]) -> uuid.UUID:
    return uuid.UUID(str(snapshot["device_id"]))
