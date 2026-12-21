import uuid

from sqlmodel import Session

from app import crud
from app.models import (
    Device,
    DeviceCategory,
    DeviceCategoryCreate,
    DeviceCreate,
    DeviceStatus,
)
from tests.utils.utils import random_lower_string


def random_device_code() -> str:
    return f"DEV-{uuid.uuid4().hex[:12].upper()}"


def create_random_device_category(
    db: Session,
    *,
    name: str | None = None,
) -> DeviceCategory:
    category_in = DeviceCategoryCreate(name=name or random_lower_string())
    return crud.create_device_category(session=db, category_in=category_in)


def create_random_device(
    db: Session,
    *,
    device_code: str | None = None,
    name: str | None = None,
    status: DeviceStatus = DeviceStatus.idle,
    responsible_user_id: uuid.UUID | None = None,
    category_ids: list[uuid.UUID] | None = None,
) -> Device:
    device_in = DeviceCreate(
        device_code=device_code or random_device_code(),
        name=name or random_lower_string(),
        responsible_user_id=responsible_user_id,
        category_ids=category_ids or [],
    )
    device = crud.create_device(session=db, device_in=device_in)
    if status is not DeviceStatus.idle:
        device.status = status
        db.add(device)
        db.commit()
        db.refresh(device)
    return device
