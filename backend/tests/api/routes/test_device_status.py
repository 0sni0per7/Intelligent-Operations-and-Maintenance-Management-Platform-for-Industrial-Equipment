import uuid

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.device_lifecycle.models import DeviceDeletionReason
from app.models import DeviceStatus
from tests.utils.device import create_random_device


def devices_url(path: str = "/") -> str:
    return f"{settings.API_V1_STR}/devices{path}"


def recycle_bin_url(path: str = "/") -> str:
    return f"{settings.API_V1_STR}/device-recycle-bin{path}"


def test_superuser_can_transition_device_status(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    device = create_random_device(db)
    original_version = device.version

    response = client.post(
        devices_url(f"/{device.id}/status-transitions"),
        headers=superuser_token_headers,
        json={
            "target_status": DeviceStatus.in_service.value,
            "reason": "Commissioned for production.",
            "expected_version": original_version,
            "idempotency_key": "api-status-in-service",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == DeviceStatus.in_service.value
    assert response.json()["version"] == original_version + 1


def test_normal_user_cannot_transition_status(
    client: TestClient,
    normal_user_token_headers: dict[str, str],
    db: Session,
) -> None:
    device = create_random_device(db)

    response = client.post(
        devices_url(f"/{device.id}/status-transitions"),
        headers=normal_user_token_headers,
        json={
            "target_status": DeviceStatus.in_service.value,
            "reason": "Not allowed.",
            "expected_version": device.version,
            "idempotency_key": "api-status-not-allowed",
        },
    )

    assert response.status_code == 403


def test_invalid_status_transition_returns_conflict(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    device = create_random_device(db)

    response = client.post(
        devices_url(f"/{device.id}/status-transitions"),
        headers=superuser_token_headers,
        json={
            "target_status": DeviceStatus.scrapped.value,
            "reason": "Illegal direct scrap.",
            "expected_version": device.version,
            "idempotency_key": "api-status-invalid",
        },
    )

    assert response.status_code == 409


def test_status_transition_requires_reason(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    device = create_random_device(db)

    response = client.post(
        devices_url(f"/{device.id}/status-transitions"),
        headers=superuser_token_headers,
        json={
            "target_status": DeviceStatus.in_service.value,
            "reason": "   ",
            "expected_version": device.version,
            "idempotency_key": "api-status-blank",
        },
    )

    assert response.status_code == 422


def test_returning_to_idle_does_not_require_reason(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    device = create_random_device(db, status=DeviceStatus.in_service)

    response = client.post(
        devices_url(f"/{device.id}/status-transitions"),
        headers=superuser_token_headers,
        json={
            "target_status": DeviceStatus.idle.value,
            "expected_version": device.version,
            "idempotency_key": "api-status-return-idle",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == DeviceStatus.idle.value


def test_recycled_device_status_transition_returns_conflict(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    device = create_random_device(db)
    delete_response = client.request(
        "DELETE",
        devices_url(f"/{device.id}"),
        headers=superuser_token_headers,
        json={
            "reason_code": DeviceDeletionReason.DEACTIVATED.value,
            "expected_version": device.version,
            "idempotency_key": "api-delete-status-conflict",
        },
    )

    response = client.post(
        devices_url(f"/{device.id}/status-transitions"),
        headers=superuser_token_headers,
        json={
            "target_status": DeviceStatus.in_service.value,
            "reason": "Deleted device.",
            "expected_version": delete_response.json()["device_version"],
            "idempotency_key": "api-status-recycled",
        },
    )

    assert response.status_code == 409


def test_status_transition_missing_device_returns_not_found(
    client: TestClient,
    superuser_token_headers: dict[str, str],
) -> None:
    response = client.post(
        devices_url(f"/{uuid.uuid4()}/status-transitions"),
        headers=superuser_token_headers,
        json={
            "target_status": DeviceStatus.in_service.value,
            "reason": "Missing device.",
            "expected_version": 1,
            "idempotency_key": "api-status-missing",
        },
    )

    assert response.status_code == 404
