import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from app import crud
from app.api.deps import (
    CurrentUser,
    SessionDep,
    get_current_active_superuser,
)
from app.api.device_errors import device_error_responses, raise_device_crud_error
from app.errors import DeviceCRUDError
from app.models import (
    DeviceCategoriesPublic,
    DeviceCategoryCreate,
    DeviceCategoryPublic,
    DeviceCategoryUpdate,
    Message,
)

router = APIRouter(prefix="/device-categories", tags=["device-categories"])


@router.get(
    "/",
    response_model=DeviceCategoriesPublic,
    responses=device_error_responses(),
)
def read_device_categories(
    session: SessionDep,
    _current_user: CurrentUser,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
) -> Any:
    categories, count = crud.list_device_categories(
        session=session,
        skip=skip,
        limit=limit,
    )
    categories_public = [
        DeviceCategoryPublic.model_validate(category) for category in categories
    ]
    return DeviceCategoriesPublic(data=categories_public, count=count)


@router.get(
    "/{category_id}",
    response_model=DeviceCategoryPublic,
    responses=device_error_responses(not_found=True),
)
def read_device_category(
    session: SessionDep,
    _current_user: CurrentUser,
    category_id: uuid.UUID,
) -> Any:
    category = crud.get_device_category(session=session, category_id=category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Device category not found")
    return category


@router.post(
    "/",
    dependencies=[Depends(get_current_active_superuser)],
    response_model=DeviceCategoryPublic,
    responses=device_error_responses(conflict=True),
)
def create_device_category(
    *,
    session: SessionDep,
    category_in: DeviceCategoryCreate,
) -> Any:
    try:
        return crud.create_device_category(session=session, category_in=category_in)
    except DeviceCRUDError as exc:
        raise_device_crud_error(exc)


@router.put(
    "/{category_id}",
    dependencies=[Depends(get_current_active_superuser)],
    response_model=DeviceCategoryPublic,
    responses=device_error_responses(not_found=True, conflict=True),
)
def update_device_category(
    *,
    session: SessionDep,
    category_id: uuid.UUID,
    category_in: DeviceCategoryUpdate,
) -> Any:
    category = crud.get_device_category(session=session, category_id=category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Device category not found")

    try:
        return crud.update_device_category(
            session=session,
            db_category=category,
            category_in=category_in,
        )
    except DeviceCRUDError as exc:
        raise_device_crud_error(exc)


@router.delete(
    "/{category_id}",
    dependencies=[Depends(get_current_active_superuser)],
    response_model=Message,
    responses=device_error_responses(not_found=True, conflict=True),
)
def delete_device_category(*, session: SessionDep, category_id: uuid.UUID) -> Message:
    category = crud.get_device_category(session=session, category_id=category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Device category not found")

    try:
        crud.delete_device_category(session=session, db_category=category)
    except DeviceCRUDError as exc:
        raise_device_crud_error(exc)
    return Message(message="Device category deleted successfully")
