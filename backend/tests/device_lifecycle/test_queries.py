from sqlmodel import Session

from app import crud
from app.core.config import settings
from app.device_lifecycle.commands import soft_delete_device
from app.device_lifecycle.models import DeviceDeletionReason
from app.device_lifecycle.queries import list_recycle_bin
from app.device_lifecycle.schemas import DeviceSoftDeleteRequest
from app.models import User
from tests.utils.device import create_random_device


def get_superuser(db: Session) -> User:
    user = crud.get_user_by_email(session=db, email=settings.FIRST_SUPERUSER)
    assert user is not None
    return user


def test_recycle_bin_supports_filters_and_pagination(db: Session) -> None:
    actor = get_superuser(db)
    first = create_random_device(db, device_code="Bin-One")
    second = create_random_device(db, device_code="Bin-Two")
    for index, device in enumerate((first, second), start=1):
        soft_delete_device(
            session=db,
            device_id=device.id,
            actor=actor,
            command=DeviceSoftDeleteRequest(
                reason_code=DeviceDeletionReason.DATA_ERROR,
                expected_version=device.version,
                idempotency_key=f"delete-recycle-query-{index}",
            ),
        )

    entries, count = list_recycle_bin(session=db)
    page, page_count = list_recycle_bin(session=db, skip=0, limit=1)
    by_code, code_count = list_recycle_bin(session=db, device_code=" Bin-Two ")
    by_reason, reason_count = list_recycle_bin(
        session=db,
        reason_code=DeviceDeletionReason.DATA_ERROR,
    )

    assert count == 2
    assert entries[0].device.id == second.id
    assert len(page) == 1
    assert page_count == 2
    assert [entry.device.id for entry in by_code] == [second.id]
    assert code_count == 1
    assert reason_count == 2
    assert {entry.device.id for entry in by_reason} == {first.id, second.id}
