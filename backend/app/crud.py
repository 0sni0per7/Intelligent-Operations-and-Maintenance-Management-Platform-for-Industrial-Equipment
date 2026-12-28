import uuid
from typing import Any, cast

from sqlalchemy import delete, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload
from sqlmodel import Session, col, select

from app.core.security import get_password_hash, verify_password
from app.device_history.commands import HistoryActor, append_device_history_revision
from app.device_history.models import DeviceHistoryOperationType
from app.device_lifecycle.errors import DeviceVersionConflict
from app.device_lifecycle.models import DeviceDeletionCycle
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
    DeviceCreate,
    DeviceStatus,
    DeviceUpdate,
    Item,
    ItemCreate,
    User,
    UserCreate,
    UserUpdate,
    get_datetime_utc,
    normalize_device_code,
)

DEVICE_CODE_UNIQUE_INDEX = "ix_device_device_code"
DEVICE_CATEGORY_NAME_UNIQUE_INDEX = "ix_device_category_name"
DEVICE_CATEGORY_FK = "fk_dcl_category_id_category"
DEVICE_CATEGORIES_LOAD = selectinload(cast(Any, Device.categories))


def _active_device_condition() -> Any:
    return (
        ~select(DeviceDeletionCycle.id)
        .where(
            DeviceDeletionCycle.device_id == Device.id,
            col(DeviceDeletionCycle.closed_at).is_(None),
        )
        .exists()
    )


def create_user(*, session: Session, user_create: UserCreate) -> User:
    db_obj = User.model_validate(
        user_create, update={"hashed_password": get_password_hash(user_create.password)}
    )
    session.add(db_obj)
    session.commit()
    session.refresh(db_obj)
    return db_obj


def update_user(*, session: Session, db_user: User, user_in: UserUpdate) -> Any:
    user_data = user_in.model_dump(exclude_unset=True)
    extra_data = {}
    if "password" in user_data:
        password = user_data["password"]
        hashed_password = get_password_hash(password)
        extra_data["hashed_password"] = hashed_password
    db_user.sqlmodel_update(user_data, update=extra_data)
    session.add(db_user)
    session.commit()
    session.refresh(db_user)
    return db_user


def get_user_by_email(*, session: Session, email: str) -> User | None:
    statement = select(User).where(User.email == email)
    session_user = session.exec(statement).first()
    return session_user


# Dummy hash to use for timing attack prevention when user is not found
# This is an Argon2 hash of a random password, used to ensure constant-time comparison
DUMMY_HASH = "$argon2id$v=19$m=65536,t=3,p=4$MjQyZWE1MzBjYjJlZTI0Yw$YTU4NGM5ZTZmYjE2NzZlZjY0ZWY3ZGRkY2U2OWFjNjk"


def authenticate(*, session: Session, email: str, password: str) -> User | None:
    db_user = get_user_by_email(session=session, email=email)
    if not db_user:
        # Prevent timing attacks by running password verification even when user doesn't exist
        # This ensures the response time is similar whether or not the email exists
        verify_password(password, DUMMY_HASH)
        return None
    verified, updated_password_hash = verify_password(password, db_user.hashed_password)
    if not verified:
        return None
    if updated_password_hash:
        db_user.hashed_password = updated_password_hash
        session.add(db_user)
        session.commit()
        session.refresh(db_user)
    return db_user


def create_item(*, session: Session, item_in: ItemCreate, owner_id: uuid.UUID) -> Item:
    db_item = Item.model_validate(item_in, update={"owner_id": owner_id})
    session.add(db_item)
    session.commit()
    session.refresh(db_item)
    return db_item


def _integrity_constraint_name(exc: IntegrityError) -> str | None:
    diagnostic = getattr(exc.orig, "diag", None)
    constraint_name = getattr(diagnostic, "constraint_name", None)
    return constraint_name if isinstance(constraint_name, str) else None


def _integrity_violates(exc: IntegrityError, constraint_name: str) -> bool:
    return _integrity_constraint_name(exc) == constraint_name or constraint_name in str(
        exc.orig
    )


def get_device(*, session: Session, device_id: uuid.UUID) -> Device | None:
    statement = (
        select(Device)
        .where(Device.id == device_id, _active_device_condition())
        .options(DEVICE_CATEGORIES_LOAD)
    )
    return session.exec(statement).first()


def get_device_by_code(
    *,
    session: Session,
    device_code: str,
    exclude_device_id: uuid.UUID | None = None,
) -> Device | None:
    statement = select(Device).where(
        Device.device_code == normalize_device_code(device_code),
        _active_device_condition(),
    )
    if exclude_device_id is not None:
        statement = statement.where(Device.id != exclude_device_id)
    statement = statement.options(DEVICE_CATEGORIES_LOAD)
    return session.exec(statement).first()


def get_active_responsible_user(*, session: Session, user_id: uuid.UUID) -> User | None:
    statement = (
        select(User)
        .where(User.id == user_id, col(User.is_active).is_(True))
        .with_for_update()
    )
    return session.exec(statement).first()


def _get_device_categories(
    *, session: Session, category_ids: list[uuid.UUID]
) -> list[DeviceCategory]:
    unique_ids = set(category_ids)
    if not unique_ids:
        return []

    statement = select(DeviceCategory).where(col(DeviceCategory.id).in_(unique_ids))
    categories = list(session.exec(statement).all())
    found_ids = {category.id for category in categories}
    missing_ids = unique_ids - found_ids
    if missing_ids:
        raise DeviceCategoriesNotFound(missing_ids)
    return categories


def _add_device_category_links(
    *,
    session: Session,
    device_id: uuid.UUID,
    category_ids: list[uuid.UUID],
) -> None:
    for category_id in dict.fromkeys(category_ids):
        session.add(DeviceCategoryLink(device_id=device_id, category_id=category_id))


def _replace_device_categories(
    *,
    session: Session,
    device_id: uuid.UUID,
    category_ids: list[uuid.UUID],
) -> None:
    statement = delete(DeviceCategoryLink).where(
        col(DeviceCategoryLink.device_id) == device_id
    )
    session.exec(statement)
    _add_device_category_links(
        session=session,
        device_id=device_id,
        category_ids=category_ids,
    )


def _require_device(*, session: Session, device_id: uuid.UUID) -> Device:
    device = get_device(session=session, device_id=device_id)
    if device is None:
        raise RuntimeError("Device was not found after persistence")
    return device


def create_device(
    *,
    session: Session,
    device_in: DeviceCreate,
    actor: User | None = None,
) -> Device:
    normalized_code = normalize_device_code(device_in.device_code)
    try:
        if get_device_by_code(session=session, device_code=normalized_code):
            raise DeviceCodeConflict(normalized_code)

        if device_in.responsible_user_id is not None:
            responsible_user = get_active_responsible_user(
                session=session,
                user_id=device_in.responsible_user_id,
            )
            if responsible_user is None:
                raise ResponsibleUserUnavailable(device_in.responsible_user_id)

        categories = _get_device_categories(
            session=session,
            category_ids=device_in.category_ids,
        )

        device_data = device_in.model_dump(exclude={"category_ids"})
        device_data["device_code"] = normalized_code
        db_device = Device.model_validate(device_data)
        session.add(db_device)
        session.flush()
        _add_device_category_links(
            session=session,
            device_id=db_device.id,
            category_ids=[category.id for category in categories],
        )
        if actor is not None:
            append_device_history_revision(
                session=session,
                device=db_device,
                operation_type=DeviceHistoryOperationType.DEVICE_CREATED,
                actor=HistoryActor.from_user(actor),
                occurred_at=db_device.created_at,
            )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if _integrity_violates(exc, DEVICE_CODE_UNIQUE_INDEX):
            raise DeviceCodeConflict(normalized_code) from exc
        raise
    except Exception:
        session.rollback()
        raise

    return _require_device(session=session, device_id=db_device.id)


def update_device(
    *,
    session: Session,
    db_device: Device,
    device_in: DeviceUpdate,
    actor: User | None = None,
) -> Device:
    update_data = device_in.model_dump(exclude_unset=True)
    expected_version = update_data.pop("expected_version")
    categories_provided = "category_ids" in update_data
    category_ids = update_data.pop("category_ids", [])
    normalized_code = db_device.device_code

    try:
        db_device = session.exec(
            select(Device).where(Device.id == db_device.id).with_for_update()
        ).one()
        if db_device.version != expected_version:
            raise DeviceVersionConflict(expected_version, db_device.version)

        if "device_code" in update_data:
            normalized_code = normalize_device_code(update_data["device_code"])
            update_data["device_code"] = normalized_code
            conflicting = get_device_by_code(
                session=session,
                device_code=normalized_code,
                exclude_device_id=db_device.id,
            )
            if conflicting is not None:
                raise DeviceCodeConflict(normalized_code)

        if (
            "responsible_user_id" in update_data
            and update_data["responsible_user_id"] is not None
        ):
            responsible_user = get_active_responsible_user(
                session=session,
                user_id=update_data["responsible_user_id"],
            )
            if responsible_user is None:
                raise ResponsibleUserUnavailable(update_data["responsible_user_id"])

        if categories_provided:
            _get_device_categories(session=session, category_ids=category_ids)

        db_device.sqlmodel_update(update_data)
        db_device.version = expected_version + 1
        session.add(db_device)
        if categories_provided:
            _replace_device_categories(
                session=session,
                device_id=db_device.id,
                category_ids=category_ids,
            )
        session.flush()
        if actor is not None:
            append_device_history_revision(
                session=session,
                device=db_device,
                operation_type=DeviceHistoryOperationType.DEVICE_UPDATED,
                actor=HistoryActor.from_user(actor),
                occurred_at=get_datetime_utc(),
            )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if _integrity_violates(exc, DEVICE_CODE_UNIQUE_INDEX):
            raise DeviceCodeConflict(normalized_code) from exc
        if categories_provided and _integrity_violates(exc, DEVICE_CATEGORY_FK):
            raise DeviceCategoriesNotFound(set(category_ids)) from exc
        raise
    except Exception:
        session.rollback()
        raise

    return _require_device(session=session, device_id=db_device.id)


def list_devices(
    *,
    session: Session,
    skip: int = 0,
    limit: int = 100,
    status: DeviceStatus | None = None,
    category_id: uuid.UUID | None = None,
    responsible_user_id: uuid.UUID | None = None,
    device_code: str | None = None,
) -> tuple[list[Device], int]:
    conditions: list[Any] = [_active_device_condition()]
    if status is not None:
        conditions.append(col(Device.status) == status)
    if responsible_user_id is not None:
        conditions.append(col(Device.responsible_user_id) == responsible_user_id)
    if device_code is not None:
        conditions.append(col(Device.device_code) == normalize_device_code(device_code))

    statement = select(Device).options(DEVICE_CATEGORIES_LOAD)
    count_statement = select(func.count()).select_from(Device)

    if category_id is not None:
        link_join = col(DeviceCategoryLink.device_id) == col(Device.id)
        statement = statement.join(DeviceCategoryLink, link_join).where(
            col(DeviceCategoryLink.category_id) == category_id
        )
        count_statement = (
            select(func.count(func.distinct(Device.id)))
            .select_from(Device)
            .join(DeviceCategoryLink, link_join)
            .where(col(DeviceCategoryLink.category_id) == category_id)
        )

    for condition in conditions:
        statement = statement.where(condition)
        count_statement = count_statement.where(condition)

    statement = (
        statement.distinct()
        .order_by(col(Device.created_at).desc())
        .offset(skip)
        .limit(limit)
    )
    devices = list(session.exec(statement).all())
    count = session.exec(count_statement).one()
    return devices, count


def get_device_category(
    *, session: Session, category_id: uuid.UUID
) -> DeviceCategory | None:
    return session.get(DeviceCategory, category_id)


def list_device_categories(
    *,
    session: Session,
    skip: int = 0,
    limit: int = 100,
) -> tuple[list[DeviceCategory], int]:
    count_statement = select(func.count()).select_from(DeviceCategory)
    statement = (
        select(DeviceCategory)
        .order_by(col(DeviceCategory.created_at).desc())
        .offset(skip)
        .limit(limit)
    )
    categories = list(session.exec(statement).all())
    count = session.exec(count_statement).one()
    return categories, count


def create_device_category(
    *, session: Session, category_in: DeviceCategoryCreate
) -> DeviceCategory:
    db_category = DeviceCategory.model_validate(category_in)
    try:
        session.add(db_category)
        session.commit()
        session.refresh(db_category)
    except IntegrityError as exc:
        session.rollback()
        if _integrity_constraint_name(exc) == DEVICE_CATEGORY_NAME_UNIQUE_INDEX:
            raise DeviceCategoryNameConflict(category_in.name) from exc
        raise
    except Exception:
        session.rollback()
        raise
    return db_category


def update_device_category(
    *,
    session: Session,
    db_category: DeviceCategory,
    category_in: DeviceCategoryUpdate,
) -> DeviceCategory:
    update_data = category_in.model_dump(exclude_unset=True)
    try:
        db_category.sqlmodel_update(update_data)
        session.add(db_category)
        session.commit()
        session.refresh(db_category)
    except IntegrityError as exc:
        session.rollback()
        if (
            "name" in update_data
            and _integrity_constraint_name(exc) == DEVICE_CATEGORY_NAME_UNIQUE_INDEX
        ):
            raise DeviceCategoryNameConflict(update_data["name"]) from exc
        raise
    except Exception:
        session.rollback()
        raise
    return db_category


def _count_category_links(*, session: Session, category_id: uuid.UUID) -> int:
    statement = (
        select(func.count())
        .select_from(DeviceCategoryLink)
        .where(DeviceCategoryLink.category_id == category_id)
    )
    return session.exec(statement).one()


def delete_device_category(*, session: Session, db_category: DeviceCategory) -> None:
    try:
        if _count_category_links(
            session=session,
            category_id=db_category.id,
        ):
            raise DeviceCategoryInUse(db_category.id)

        session.delete(db_category)
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if _integrity_violates(exc, DEVICE_CATEGORY_FK):
            raise DeviceCategoryInUse(db_category.id) from exc
        raise
    except Exception:
        session.rollback()
        raise
