import uuid

from fastapi.testclient import TestClient
from sqlmodel import Session

from app import crud
from app.core.config import settings
from app.device_lifecycle.models import DeviceDeletionReason
from app.models import Device
from tests.utils.device import create_random_device


def devices_url(path: str = "/") -> str:
    return f"{settings.API_V1_STR}/devices{path}"


def recycle_bin_url(path: str = "/") -> str:
    return f"{settings.API_V1_STR}/device-recycle-bin{path}"


def test_delete_device_is_soft_delete(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    device = create_random_device(db)

    response = client.request(
        "DELETE",
        devices_url(f"/{device.id}"),
        headers=superuser_token_headers,
        json={
            "reason_code": DeviceDeletionReason.DATA_ERROR.value,
            "expected_version": device.version,
            "idempotency_key": "api-soft-delete-1",
        },
    )

    assert response.status_code == 200
    assert db.get(Device, device.id) is not None
    assert response.json()["device_id"] == str(device.id)
    assert response.json()["device_version"] == 2
    assert crud.get_device(session=db, device_id=device.id) is None


def test_normal_user_cannot_access_recycle_bin(
    client: TestClient,
    normal_user_token_headers: dict[str, str],
) -> None:
    response = client.get(
        recycle_bin_url(),
        headers=normal_user_token_headers,
    )

    assert response.status_code == 403


def test_recycle_bin_exposes_deleted_device_only(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    device = create_random_device(db, device_code="Recycle-Only")
    delete_response = client.request(
        "DELETE",
        devices_url(f"/{device.id}"),
        headers=superuser_token_headers,
        json={
            "reason_code": DeviceDeletionReason.ELIMINATED.value,
            "expected_version": device.version,
            "idempotency_key": "api-recycle-only",
        },
    )
    assert delete_response.status_code == 200

    recycle_response = client.get(
        recycle_bin_url(),
        headers=superuser_token_headers,
    )
    detail_response = client.get(
        devices_url(f"/{device.id}"),
        headers=superuser_token_headers,
    )

    assert recycle_response.status_code == 200
    assert recycle_response.json()["count"] == 1
    assert recycle_response.json()["data"][0]["device"]["device_code"] == (
        "Recycle-Only"
    )
    assert detail_response.status_code == 404


def test_recycle_bin_restore_and_retention(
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
            "idempotency_key": "api-delete-before-retention",
        },
    )
    retention_response = client.patch(
        recycle_bin_url(f"/{device.id}/retention"),
        headers=superuser_token_headers,
        json={
            "retention_expires_at": "2036-12-07T00:00:00Z",
            "change_reason": "Extended by legal review.",
            "expected_version": delete_response.json()["device_version"],
            "idempotency_key": "api-adjust-retention",
        },
    )
    restore_response = client.post(
        recycle_bin_url(f"/{device.id}/restore"),
        headers=superuser_token_headers,
        json={
            "expected_version": retention_response.json()["device_version"],
            "idempotency_key": "api-restore-device",
        },
    )

    assert retention_response.status_code == 200
    assert restore_response.status_code == 200
    assert restore_response.json()["id"] == str(device.id)


def test_reason_correction_is_exposed_without_overwriting_original_event(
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
            "reason_code": DeviceDeletionReason.DATA_ERROR.value,
            "expected_version": device.version,
            "idempotency_key": "api-delete-before-correction",
        },
    )
    correction_response = client.post(
        recycle_bin_url(f"/{device.id}/reason-corrections"),
        headers=superuser_token_headers,
        json={
            "corrected_reason_code": DeviceDeletionReason.SCRAPPED.value,
            "correction_note": "End-of-life correction.",
            "expected_version": delete_response.json()["device_version"],
            "idempotency_key": "api-correct-reason",
        },
    )

    assert correction_response.status_code == 200
    assert correction_response.json()["reason_code"] == "scrapped"


def test_soft_delete_missing_device_returns_not_found(
    client: TestClient,
    superuser_token_headers: dict[str, str],
) -> None:
    response = client.request(
        "DELETE",
        devices_url(f"/{uuid.uuid4()}"),
        headers=superuser_token_headers,
        json={
            "reason_code": DeviceDeletionReason.DATA_ERROR.value,
            "expected_version": 1,
            "idempotency_key": "api-delete-missing",
        },
    )

    assert response.status_code == 404


def test_soft_delete_stale_version_returns_conflict(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    device = create_random_device(db)
    response = client.request(
        "DELETE",
        devices_url(f"/{device.id}"),
        headers=superuser_token_headers,
        json={
            "reason_code": DeviceDeletionReason.DATA_ERROR.value,
            "expected_version": device.version + 1,
            "idempotency_key": "api-delete-stale",
        },
    )

    assert response.status_code == 409


def test_repeated_delete_with_same_key_is_idempotent(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    device = create_random_device(db)
    payload = {
        "reason_code": DeviceDeletionReason.DATA_ERROR.value,
        "expected_version": device.version,
        "idempotency_key": "api-delete-idempotent",
    }
    first = client.request(
        "DELETE",
        devices_url(f"/{device.id}"),
        headers=superuser_token_headers,
        json=payload,
    )
    second = client.request(
        "DELETE",
        devices_url(f"/{device.id}"),
        headers=superuser_token_headers,
        json=payload,
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]


def test_recycle_bin_device_code_remains_reserved(
    client: TestClient,
    superuser_token_headers: dict[str, str],
) -> None:
    code = "Reserved-Recycle-Code"
    created = client.post(
        devices_url(),
        headers=superuser_token_headers,
        json={"device_code": code, "name": "Reserved"},
    )
    device = created.json()
    deleted = client.request(
        "DELETE",
        devices_url(f"/{device['id']}"),
        headers=superuser_token_headers,
        json={
            "reason_code": DeviceDeletionReason.DATA_ERROR.value,
            "expected_version": device["version"],
            "idempotency_key": "reserve-recycled-code-delete",
        },
    )
    duplicate = client.post(
        devices_url(),
        headers=superuser_token_headers,
        json={"device_code": code, "name": "Duplicate Reservation"},
    )
    case_variant = client.post(
        devices_url(),
        headers=superuser_token_headers,
        json={"device_code": code.lower(), "name": "Case Variant"},
    )

    assert deleted.status_code == 200
    assert duplicate.status_code == 409
    assert case_variant.status_code == 200


def test_batch_soft_delete_reports_per_device_results(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    first = create_random_device(db, device_code="Batch-Delete-One")
    second = create_random_device(db, device_code="Batch-Delete-Two")

    response = client.post(
        devices_url("/batch-deletions"),
        headers=superuser_token_headers,
        json={
            "items": [
                {
                    "device_id": str(first.id),
                    "reason_code": DeviceDeletionReason.ELIMINATED.value,
                    "expected_version": first.version,
                    "idempotency_key": "batch-delete-first",
                },
                {
                    "device_id": str(second.id),
                    "reason_code": DeviceDeletionReason.DATA_ERROR.value,
                    "expected_version": second.version + 99,
                    "idempotency_key": "batch-delete-second",
                },
            ]
        },
    )

    assert response.status_code == 200
    assert response.json()["succeeded"] == 1
    assert response.json()["failed"] == 1
    assert crud.get_device(session=db, device_id=first.id) is None
    assert crud.get_device(session=db, device_id=second.id) is not None


def test_batch_restore_keeps_failed_devices_in_recycle_bin(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    first = create_random_device(db)
    second = create_random_device(db)
    deleted_versions: dict[uuid.UUID, int] = {}
    for index, device in enumerate((first, second), start=1):
        response = client.request(
            "DELETE",
            devices_url(f"/{device.id}"),
            headers=superuser_token_headers,
            json={
                "reason_code": DeviceDeletionReason.DEACTIVATED.value,
                "expected_version": device.version,
                "idempotency_key": f"batch-restore-seed-{index}",
            },
        )
        assert response.status_code == 200
        deleted_versions[device.id] = response.json()["device_version"]

    response = client.post(
        recycle_bin_url("/batch-restores"),
        headers=superuser_token_headers,
        json={
            "items": [
                {
                    "device_id": str(first.id),
                    "expected_version": deleted_versions[first.id],
                    "idempotency_key": "batch-restore-first",
                },
                {
                    "device_id": str(second.id),
                    "expected_version": deleted_versions[second.id] + 99,
                    "idempotency_key": "batch-restore-second",
                },
            ]
        },
    )

    assert response.status_code == 200
    assert response.json()["succeeded"] == 1
    assert response.json()["failed"] == 1
    assert crud.get_device(session=db, device_id=first.id) is not None
    assert crud.get_device(session=db, device_id=second.id) is None


def test_batch_delete_requires_superuser(
    client: TestClient,
    normal_user_token_headers: dict[str, str],
    db: Session,
) -> None:
    device = create_random_device(db)
    response = client.post(
        devices_url("/batch-deletions"),
        headers=normal_user_token_headers,
        json={
            "items": [
                {
                    "device_id": str(device.id),
                    "reason_code": DeviceDeletionReason.DATA_ERROR.value,
                    "expected_version": device.version,
                    "idempotency_key": "batch-delete-forbidden",
                }
            ]
        },
    )

    assert response.status_code == 403
