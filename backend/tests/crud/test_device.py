import uuid
from collections.abc import Callable
from types import SimpleNamespace

import pytest
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from app import crud
from app.device_lifecycle.errors import DeviceVersionConflict
from app.errors import (
    DeviceCategoriesNotFound,
    DeviceCategoryInUse,
    DeviceCategoryNameConflict,
    DeviceCodeConflict,
    ResponsibleUserUnavailable,
)
from app.models import (
    Device,
    DeviceCategory,
    DeviceCategoryCreate,
    DeviceCategoryLink,
    DeviceCategoryUpdate,
    DeviceStatus,
    DeviceUpdate,
    UserCreate,
)
from tests.utils.device import (
    create_random_device,
    create_random_device_category,
)
from tests.utils.user import create_random_user
from tests.utils.utils import random_lower_string


def link_count(db: Session, device_id: uuid.UUID) -> int:
    statement = (
        select(func.count())
        .select_from(DeviceCategoryLink)
        .where(col(DeviceCategoryLink.device_id) == device_id)
    )
    return int(db.exec(statement).one())


def install_failing_commit_after_flush(
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> Callable[[], None]:
    original_commit = db.commit

    def fail_commit() -> None:
        db.flush()
        raise RuntimeError("forced commit failure")

    monkeypatch.setattr(db, "commit", fail_commit)
    return original_commit


def test_create_device_preserves_code_case_and_trims_whitespace(db: Session) -> None:
    device = create_random_device(db, device_code="  eq-001  ")

    assert device.device_code == "eq-001"
    assert device.status == DeviceStatus.idle.value
    assert device.categories == []


def test_device_codes_with_different_case_can_coexist(db: Session) -> None:
    upper = create_random_device(db, device_code="EQ-01")
    lower = create_random_device(db, device_code="eq-01")
    mixed = create_random_device(db, device_code="Eq-01")

    assert {upper.device_code, lower.device_code, mixed.device_code} == {
        "EQ-01",
        "eq-01",
        "Eq-01",
    }


def test_exact_device_code_conflict_raises(db: Session) -> None:
    create_random_device(db, device_code="EQ-DUPLICATE")

    with pytest.raises(DeviceCodeConflict):
        create_random_device(db, device_code="EQ-DUPLICATE")


def test_device_code_integrity_error_maps_to_conflict(
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    create_random_device(db, device_code="EQ-RACE")
    monkeypatch.setattr(crud, "get_device_by_code", lambda **_: None)

    with pytest.raises(DeviceCodeConflict):
        create_random_device(db, device_code="EQ-RACE")


def test_missing_responsible_user_raises(db: Session) -> None:
    with pytest.raises(ResponsibleUserUnavailable):
        create_random_device(db, responsible_user_id=uuid.uuid4())


def test_inactive_responsible_user_raises(db: Session) -> None:
    inactive_user = crud.create_user(
        session=db,
        user_create=UserCreate(
            email=f"{random_lower_string()}@example.com",
            password=random_lower_string(),
            is_active=False,
        ),
    )

    with pytest.raises(ResponsibleUserUnavailable):
        create_random_device(db, responsible_user_id=inactive_user.id)


def test_device_can_have_multiple_categories(db: Session) -> None:
    categories = [create_random_device_category(db) for _ in range(3)]

    device = create_random_device(
        db,
        category_ids=[category.id for category in categories],
    )

    assert {category.id for category in device.categories} == {
        category.id for category in categories
    }


def test_missing_category_raises_and_does_not_create_device(db: Session) -> None:
    valid_category = create_random_device_category(db)
    missing_category_id = uuid.uuid4()

    with pytest.raises(DeviceCategoriesNotFound) as exc_info:
        create_random_device(
            db,
            category_ids=[valid_category.id, missing_category_id],
        )

    assert exc_info.value.missing_ids == {missing_category_id}
    device_count = db.exec(select(func.count()).select_from(Device)).one()
    assert int(device_count) == 0


def test_get_device_by_code_is_case_sensitive(db: Session) -> None:
    device = create_random_device(db, device_code="eq-Lookup")

    result = crud.get_device_by_code(session=db, device_code=" eq-Lookup ")
    other_case = crud.get_device_by_code(session=db, device_code="EQ-LOOKUP")

    assert result is not None
    assert result.id == device.id
    assert result.categories == []
    assert other_case is None


def test_get_device_returns_categories(db: Session) -> None:
    category = create_random_device_category(db)
    device = create_random_device(db, category_ids=[category.id])

    result = crud.get_device(session=db, device_id=device.id)

    assert result is not None
    assert {item.id for item in result.categories} == {category.id}


def test_update_device_preserves_code_case_and_trims_whitespace(db: Session) -> None:
    device = create_random_device(db, device_code="EQ-ORIGINAL")

    updated = crud.update_device(
        session=db,
        db_device=device,
        device_in=DeviceUpdate(
            device_code=" eq-updated ",
            expected_version=device.version,
        ),
    )

    assert updated.device_code == "eq-updated"


def test_update_device_increments_version(db: Session) -> None:
    device = create_random_device(db)
    original_version = device.version

    updated = crud.update_device(
        session=db,
        db_device=device,
        device_in=DeviceUpdate(
            name="Versioned update",
            expected_version=original_version,
        ),
    )

    assert updated.version == original_version + 1


def test_update_device_rejects_stale_version(db: Session) -> None:
    device = create_random_device(db)

    with pytest.raises(DeviceVersionConflict):
        crud.update_device(
            session=db,
            db_device=device,
            device_in=DeviceUpdate(
                name="Stale update",
                expected_version=device.version + 1,
            ),
        )


def test_update_device_without_category_ids_preserves_categories(
    db: Session,
) -> None:
    category = create_random_device_category(db)
    device = create_random_device(db, category_ids=[category.id])

    updated = crud.update_device(
        session=db,
        db_device=device,
        device_in=DeviceUpdate(
            name="Updated device",
            expected_version=device.version,
        ),
    )

    assert updated.name == "Updated device"
    assert {item.id for item in updated.categories} == {category.id}


def test_update_device_with_empty_category_ids_clears_categories(
    db: Session,
) -> None:
    category = create_random_device_category(db)
    device = create_random_device(db, category_ids=[category.id])

    updated = crud.update_device(
        session=db,
        db_device=device,
        device_in=DeviceUpdate(
            category_ids=[],
            expected_version=device.version,
        ),
    )

    assert updated.categories == []
    assert link_count(db, device.id) == 0


def test_update_device_replaces_categories(db: Session) -> None:
    original_category = create_random_device_category(db)
    replacement_categories = [create_random_device_category(db) for _ in range(2)]
    device = create_random_device(db, category_ids=[original_category.id])

    updated = crud.update_device(
        session=db,
        db_device=device,
        device_in=DeviceUpdate(
            category_ids=[category.id for category in replacement_categories],
            expected_version=device.version,
        ),
    )

    assert {category.id for category in updated.categories} == {
        category.id for category in replacement_categories
    }
    assert original_category.id not in {category.id for category in updated.categories}


def test_failed_category_update_rolls_back_device_changes(db: Session) -> None:
    original_category = create_random_device_category(db)
    device = create_random_device(db, category_ids=[original_category.id])
    device_id = device.id
    original_name = device.name

    with pytest.raises(DeviceCategoriesNotFound):
        crud.update_device(
            session=db,
            db_device=device,
            device_in=DeviceUpdate(
                name="Should not persist",
                category_ids=[original_category.id, uuid.uuid4()],
                expected_version=device.version,
            ),
        )

    db.expire_all()
    persisted = db.get(Device, device_id)
    assert persisted is not None
    assert persisted.name == original_name
    assert {category.id for category in persisted.categories} == {original_category.id}


def test_failed_update_after_dml_rolls_back_device_and_links(
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_category = create_random_device_category(db)
    replacement_category = create_random_device_category(db)
    device = create_random_device(
        db,
        name="Original device",
        category_ids=[original_category.id],
    )
    device_id = device.id
    original_commit = install_failing_commit_after_flush(db, monkeypatch)

    with pytest.raises(RuntimeError, match="forced commit failure"):
        crud.update_device(
            session=db,
            db_device=device,
            device_in=DeviceUpdate(
                name="Should not persist",
                category_ids=[replacement_category.id],
                expected_version=device.version,
            ),
        )

    monkeypatch.setattr(db, "commit", original_commit)
    db.expire_all()
    persisted = db.get(Device, device_id)
    assert persisted is not None
    assert persisted.name == "Original device"
    assert {category.id for category in persisted.categories} == {original_category.id}


def test_no_physical_device_delete_crud_entrypoint() -> None:
    assert not hasattr(crud, "delete_device")


def test_delete_referenced_category_raises(db: Session) -> None:
    category = create_random_device_category(db)
    create_random_device(db, category_ids=[category.id])

    with pytest.raises(DeviceCategoryInUse):
        crud.delete_device_category(session=db, db_category=category)

    assert db.get(DeviceCategory, category.id) is not None


def test_concurrent_category_delete_integrity_error_maps_to_in_use(
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    category = create_random_device_category(db)
    create_random_device(db, category_ids=[category.id])
    category_id = category.id
    monkeypatch.setattr(crud, "_count_category_links", lambda **_: 0)

    with pytest.raises(DeviceCategoryInUse):
        crud.delete_device_category(session=db, db_category=category)

    db.expire_all()
    assert db.get(DeviceCategory, category_id) is not None


def test_delete_unreferenced_category_succeeds(db: Session) -> None:
    category = create_random_device_category(db)
    category_id = category.id

    crud.delete_device_category(session=db, db_category=category)

    assert db.get(DeviceCategory, category_id) is None


def test_create_device_category_rolls_back_unexpected_error(
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, count_before = crud.list_device_categories(session=db)
    original_commit = install_failing_commit_after_flush(db, monkeypatch)

    with pytest.raises(RuntimeError, match="forced commit failure"):
        crud.create_device_category(
            session=db,
            category_in=DeviceCategoryCreate(name=random_lower_string()),
        )

    monkeypatch.setattr(db, "commit", original_commit)
    db.expire_all()
    _, count_after = crud.list_device_categories(session=db)
    assert count_after == count_before


def test_create_duplicate_device_category_name_raises(db: Session) -> None:
    category = create_random_device_category(db)

    with pytest.raises(DeviceCategoryNameConflict):
        crud.create_device_category(
            session=db,
            category_in=DeviceCategoryCreate(name=category.name),
        )


def test_create_normalized_duplicate_device_category_name_raises(
    db: Session,
) -> None:
    create_random_device_category(db, name="Shared Category")

    with pytest.raises(DeviceCategoryNameConflict):
        crud.create_device_category(
            session=db,
            category_in=DeviceCategoryCreate(name="  Shared Category  "),
        )


def test_update_device_category(db: Session) -> None:
    category = create_random_device_category(db)

    fetched = crud.get_device_category(session=db, category_id=category.id)
    assert fetched is not None
    assert fetched.id == category.id

    updated = crud.update_device_category(
        session=db,
        db_category=category,
        category_in=DeviceCategoryUpdate(
            name="Updated category",
            description="Updated description",
        ),
    )

    assert updated.name == "Updated category"
    assert updated.description == "Updated description"


def test_update_device_category_to_existing_name_raises_and_preserves_name(
    db: Session,
) -> None:
    existing = create_random_device_category(db, name="Existing Category")
    category = create_random_device_category(db, name="Original Category")
    category_id = category.id

    with pytest.raises(DeviceCategoryNameConflict):
        crud.update_device_category(
            session=db,
            db_category=category,
            category_in=DeviceCategoryUpdate(name=existing.name),
        )

    db.expire_all()
    persisted = db.get(DeviceCategory, category_id)
    assert persisted is not None
    assert persisted.name == "Original Category"


def test_update_device_category_keeping_current_name_succeeds(db: Session) -> None:
    category = create_random_device_category(db, name="Current Category")

    updated = crud.update_device_category(
        session=db,
        db_category=category,
        category_in=DeviceCategoryUpdate(
            name=category.name,
            description="Updated description",
        ),
    )

    assert updated.name == "Current Category"
    assert updated.description == "Updated description"


def test_unrelated_integrity_error_is_not_category_name_conflict(
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class OtherDatabaseError(Exception):
        diag: SimpleNamespace

    original_error = OtherDatabaseError("other constraint")
    original_error.diag = SimpleNamespace(constraint_name="some_other_constraint")
    integrity_error = IntegrityError("INSERT", {}, original_error)
    original_commit = db.commit

    def fail_with_other_integrity_error() -> None:
        db.flush()
        raise integrity_error

    monkeypatch.setattr(db, "commit", fail_with_other_integrity_error)

    with pytest.raises(IntegrityError) as exc_info:
        crud.create_device_category(
            session=db,
            category_in=DeviceCategoryCreate(name=random_lower_string()),
        )

    monkeypatch.setattr(db, "commit", original_commit)
    assert not isinstance(exc_info.value, DeviceCategoryNameConflict)
    assert exc_info.value is integrity_error


def test_update_device_category_rolls_back_unexpected_error(
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    category = create_random_device_category(db)
    category_id = category.id
    original_name = category.name
    original_commit = install_failing_commit_after_flush(db, monkeypatch)

    with pytest.raises(RuntimeError, match="forced commit failure"):
        crud.update_device_category(
            session=db,
            db_category=category,
            category_in=DeviceCategoryUpdate(name="Should not persist"),
        )

    monkeypatch.setattr(db, "commit", original_commit)
    db.expire_all()
    persisted = db.get(DeviceCategory, category_id)
    assert persisted is not None
    assert persisted.name == original_name


def test_delete_device_category_rolls_back_unexpected_error(
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    category = create_random_device_category(db)
    category_id = category.id
    original_commit = install_failing_commit_after_flush(db, monkeypatch)

    with pytest.raises(RuntimeError, match="forced commit failure"):
        crud.delete_device_category(session=db, db_category=category)

    monkeypatch.setattr(db, "commit", original_commit)
    db.expire_all()
    assert db.get(DeviceCategory, category_id) is not None


def test_list_device_categories_supports_pagination(db: Session) -> None:
    categories = [create_random_device_category(db) for _ in range(2)]

    page, count = crud.list_device_categories(session=db, skip=0, limit=1)

    assert len(page) == 1
    assert page[0].id in {category.id for category in categories}
    assert count == 2


def test_list_devices_supports_filters_and_pagination(db: Session) -> None:
    active_user = crud.create_user(
        session=db,
        user_create=UserCreate(
            email=f"{random_lower_string()}@example.com",
            password=random_lower_string(),
        ),
    )
    category = create_random_device_category(db)
    matching = create_random_device(
        db,
        device_code="EQ-FILTER",
        status=DeviceStatus.maintenance,
        responsible_user_id=active_user.id,
        category_ids=[category.id],
    )
    create_random_device(db, status=DeviceStatus.idle)

    by_status, status_count = crud.list_devices(
        session=db,
        status=DeviceStatus.maintenance,
    )
    by_category, category_count = crud.list_devices(
        session=db,
        category_id=category.id,
    )
    by_user, user_count = crud.list_devices(
        session=db,
        responsible_user_id=active_user.id,
    )
    by_code, code_count = crud.list_devices(
        session=db,
        device_code=" EQ-FILTER ",
    )
    page, total_count = crud.list_devices(session=db, skip=0, limit=1)

    assert [device.id for device in by_status] == [matching.id]
    assert status_count == 1
    assert [device.id for device in by_category] == [matching.id]
    assert category_count == 1
    assert [device.id for device in by_user] == [matching.id]
    assert user_count == 1
    assert [device.id for device in by_code] == [matching.id]
    assert code_count == 1
    by_other_case, other_case_count = crud.list_devices(
        session=db,
        device_code="eq-filter",
    )
    assert by_other_case == []
    assert other_case_count == 0
    assert len(page) == 1
    assert total_count == 2


def test_list_devices_category_filter_deduplicates_multi_category_device(
    db: Session,
) -> None:
    first_category = create_random_device_category(db)
    second_category = create_random_device_category(db)
    device = create_random_device(
        db,
        category_ids=[first_category.id, second_category.id],
    )

    first_result, first_count = crud.list_devices(
        session=db,
        category_id=first_category.id,
    )
    second_result, second_count = crud.list_devices(
        session=db,
        category_id=second_category.id,
    )

    assert [item.id for item in first_result] == [device.id]
    assert first_count == 1
    assert [item.id for item in second_result] == [device.id]
    assert second_count == 1


def test_update_responsible_user_to_active_user(db: Session) -> None:
    responsible_user = create_random_user(db)
    device = create_random_device(db)

    updated = crud.update_device(
        session=db,
        db_device=device,
        device_in=DeviceUpdate(
            responsible_user_id=responsible_user.id,
            expected_version=device.version,
        ),
    )

    assert updated.responsible_user_id == responsible_user.id


def test_update_responsible_user_to_inactive_user_rolls_back_fields(
    db: Session,
) -> None:
    category = create_random_device_category(db)
    device = create_random_device(
        db,
        name="Original name",
        category_ids=[category.id],
    )
    device_id = device.id
    inactive_user = crud.create_user(
        session=db,
        user_create=UserCreate(
            email=f"{random_lower_string()}@example.com",
            password=random_lower_string(),
            is_active=False,
        ),
    )

    with pytest.raises(ResponsibleUserUnavailable):
        crud.update_device(
            session=db,
            db_device=device,
            device_in=DeviceUpdate(
                name="Should not persist",
                responsible_user_id=inactive_user.id,
                expected_version=device.version,
            ),
        )

    db.expire_all()
    persisted = db.get(Device, device_id)
    assert persisted is not None
    assert persisted.name == "Original name"
    assert persisted.responsible_user_id is None
    assert {item.id for item in persisted.categories} == {category.id}


def test_update_responsible_user_to_none(db: Session) -> None:
    responsible_user = create_random_user(db)
    device = create_random_device(
        db,
        responsible_user_id=responsible_user.id,
    )

    updated = crud.update_device(
        session=db,
        db_device=device,
        device_in=DeviceUpdate(
            responsible_user_id=None,
            expected_version=device.version,
        ),
    )

    assert updated.responsible_user_id is None
