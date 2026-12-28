from fastapi import APIRouter

from app.api.routes import (
    device_categories,
    device_history,
    device_recycle_bin,
    device_status,
    devices,
    items,
    login,
    private,
    users,
    utils,
)
from app.core.config import settings

api_router = APIRouter()
api_router.include_router(login.router)
api_router.include_router(users.router)
api_router.include_router(utils.router)
api_router.include_router(items.router)
api_router.include_router(devices.router)
api_router.include_router(device_history.router)
api_router.include_router(device_categories.router)
api_router.include_router(device_recycle_bin.router)
api_router.include_router(device_status.router)


if settings.FASTAPI_ENV == "development":
    api_router.include_router(private.router)
