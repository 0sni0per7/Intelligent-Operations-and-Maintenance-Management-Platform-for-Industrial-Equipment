import uuid

from fastapi.testclient import TestClient
from sqlmodel import Session

from app import crud
from app.core.config import settings
from app.models import Device, DeviceStatus, UserCreate
from tests.utils.device import (
    create_random_device,
    create_random_device_category,
)
from tests.utils.user import create_random_user
from tests.utils.utils import random_lower_string


def devices_url(path: str = "/") -> str:
    return f"{settings.API_V1_STR}/devices{path}"


def test_read_devices_requires_authentication(client: TestClient) -> None:
    response = client.get(devices_url())

    assert response.status_code == 401


def test_read_devices_as_normal_user(
    client: TestClient,
    normal_user_token_headers: dict[str, str],
    db: Session,
) -> None:
    create_random_device(db)
    create_random_device(db)

    response = client.get(devices_url(), headers=normal_user_token_headers)

    assert response.status_code == 200
    assert response.json()["count"] >= 2


def test_read_devices_supports_filters(
    client: TestClient,
    normal_user_token_headers: dict[str, str],
    db: Session,
) -> None:
    responsible_user = create_random_user(db)
    category = create_random_device_category(db)
    matching = create_random_device(
        db,
        device_code="eq-Api-Filter",
        status=DeviceStatus.maintenance,
        responsible_user_id=responsible_user.id,
        category_ids=[category.id],
    )
    create_random_device(db)

    response = client.get(
        devices_url(),
        headers=normal_user_token_headers,
        params={
            "status": DeviceStatus.maintenance.value,
            "category_id": str(category.id),
            "responsible_user_id": str(responsible_user.id),
            "device_code": " eq-Api-Filter ",
        },
    )

    assert response.status_code == 200
    content = response.json()
    assert content["count"] == 1
    assert [item["id"] for item in content["data"]] == [str(matching.id)]


def test_read_devices_validates_pagination(
    client: TestClient,
    normal_user_token_headers: dict[str, str],
) -> None:
    assert (
        client.get(
            devices_url(),
            headers=normal_user_token_headers,
            params={"skip": -1},
        ).status_code
        == 422
    )
    assert (
        client.get(
            devices_url(),
            headers=normal_user_token_headers,
            params={"limit": 101},
        ).status_code
        == 422
    )


def test_read_device_detail_and_not_found(
    client: TestClient,
    normal_user_token_headers: dict[str, str],
    db: Session,
) -> None:
    category = create_random_device_category(db)
    device = create_random_device(db, category_ids=[category.id])

    response = client.get(
        devices_url(f"/{device.id}"),
        headers=normal_user_token_headers,
    )
    missing_response = client.get(
        devices_url(f"/{uuid.uuid4()}"),
        headers=normal_user_token_headers,
    )

    assert response.status_code == 200
    assert response.json()["id"] == str(device.id)
    assert response.json()["categories"][0]["id"] == str(category.id)
    assert missing_response.status_code == 404
    assert missing_response.json()["detail"] == "Device not found"


def test_create_device_requires_authentication(client: TestClient) -> None:
    response = client.post(
        devices_url(),
        json={"device_code": "EQ-NO-AUTH", "name": "Device"},
    )

    assert response.status_code == 401


def test_create_device_requires_superuser(
    client: TestClient,
    normal_user_token_headers: dict[str, str],
) -> None:
    response = client.post(
        devices_url(),
        headers=normal_user_token_headers,
        json={"device_code": "EQ-NORMAL", "name": "Device"},
    )

    assert response.status_code == 403


def test_create_device_as_superuser(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    category = create_random_device_category(db)

    response = client.post(
        devices_url(),
        headers=superuser_token_headers,
        json={
            "device_code": "  eq-Api-Create  ",
            "name": "API Device",
            "category_ids": [str(category.id)],
        },
    )

    assert response.status_code == 200
    content = response.json()
    assert content["device_code"] == "eq-Api-Create"
    assert content["status"] == DeviceStatus.idle.value
    assert content["version"] == 1
    assert content["categories"][0]["id"] == str(category.id)


def test_create_device_duplicate_code_returns_conflict(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    create_random_device(db, device_code="EQ-API-DUPLICATE")

    response = client.post(
        devices_url(),
        headers=superuser_token_headers,
        json={"device_code": "EQ-API-DUPLICATE", "name": "Duplicate"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Device code already exists"


def test_create_device_case_variants_can_coexist(
    client: TestClient,
    superuser_token_headers: dict[str, str],
) -> None:
    first = client.post(
        devices_url(),
        headers=superuser_token_headers,
        json={"device_code": "case-variant", "name": "Lower"},
    )
    second = client.post(
        devices_url(),
        headers=superuser_token_headers,
        json={"device_code": "CASE-VARIANT", "name": "Upper"},
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["device_code"] == "case-variant"
    assert second.json()["device_code"] == "CASE-VARIANT"


def test_create_device_rejects_status_field(
    client: TestClient,
    superuser_token_headers: dict[str, str],
) -> None:
    response = client.post(
        devices_url(),
        headers=superuser_token_headers,
        json={
            "device_code": "EQ-IDLE",
            "name": "Device",
            "status": DeviceStatus.maintenance.value,
        },
    )

    assert response.status_code == 422


def test_create_device_with_unavailable_responsible_user_returns_422(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    inactive_user = crud.create_user(
        session=db,
        user_create=UserCreate(
            email=f"{random_lower_string()}@example.com",
            password=random_lower_string(),
            is_active=False,
        ),
    )

    response = client.post(
        devices_url(),
        headers=superuser_token_headers,
        json={
            "device_code": "EQ-INACTIVE-USER",
            "name": "Device",
            "responsible_user_id": str(inactive_user.id),
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "Responsible user does not exist or is inactive"


def test_create_device_with_missing_categories_returns_422(
    client: TestClient,
    superuser_token_headers: dict[str, str],
) -> None:
    response = client.post(
        devices_url(),
        headers=superuser_token_headers,
        json={
            "device_code": "EQ-MISSING-CATEGORY",
            "name": "Device",
            "category_ids": [str(uuid.uuid4())],
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "One or more device categories do not exist"


def test_update_device_as_superuser(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    original_category = create_random_device_category(db)
    replacement_category = create_random_device_category(db)
    device = create_random_device(db, category_ids=[original_category.id])
    original_version = device.version

    response = client.put(
        devices_url(f"/{device.id}"),
        headers=superuser_token_headers,
        json={
            "expected_version": original_version,
            "device_code": " eq-api-updated ",
            "name": "Updated API Device",
            "category_ids": [str(replacement_category.id)],
        },
    )

    assert response.status_code == 200
    content = response.json()
    assert content["device_code"] == "eq-api-updated"
    assert content["name"] == "Updated API Device"
    assert [item["id"] for item in content["categories"]] == [
        str(replacement_category.id)
    ]
    assert content["version"] == original_version + 1


def test_update_device_permissions_and_not_found(
    client: TestClient,
    normal_user_token_headers: dict[str, str],
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    device = create_random_device(db)

    normal_response = client.put(
        devices_url(f"/{device.id}"),
        headers=normal_user_token_headers,
        json={"name": "Not allowed", "expected_version": device.version},
    )
    missing_response = client.put(
        devices_url(f"/{uuid.uuid4()}"),
        headers=superuser_token_headers,
        json={"name": "Missing", "expected_version": 1},
    )

    assert normal_response.status_code == 403
    assert missing_response.status_code == 404
    assert missing_response.json()["detail"] == "Device not found"


def test_update_device_rejects_null_for_non_nullable_fields(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    device = create_random_device(db)

    for payload in (
        {"device_code": None, "expected_version": 1},
        {"name": None, "expected_version": 1},
    ):
        response = client.put(
            devices_url(f"/{device.id}"),
            headers=superuser_token_headers,
            json=payload,
        )
        assert response.status_code == 422


def test_generic_update_rejects_status_field(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    device = create_random_device(db)

    response = client.put(
        devices_url(f"/{device.id}"),
        headers=superuser_token_headers,
        json={
            "expected_version": device.version,
            "status": DeviceStatus.scrapped.value,
        },
    )

    assert response.status_code == 422


def test_stale_device_version_returns_conflict(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    device = create_random_device(db)

    response = client.put(
        devices_url(f"/{device.id}"),
        headers=superuser_token_headers,
        json={
            "name": "Stale update",
            "expected_version": device.version + 1,
        },
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Device version conflict"


def test_update_device_relationship_semantics(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    responsible_user = create_random_user(db)
    category = create_random_device_category(db)
    device = create_random_device(
        db,
        responsible_user_id=responsible_user.id,
        category_ids=[category.id],
    )
    original_version = device.version

    omitted_response = client.put(
        devices_url(f"/{device.id}"),
        headers=superuser_token_headers,
        json={"name": "Renamed Device", "expected_version": original_version},
    )
    clear_relationships_response = client.put(
        devices_url(f"/{device.id}"),
        headers=superuser_token_headers,
        json={
            "expected_version": original_version + 1,
            "responsible_user_id": None,
            "category_ids": [],
        },
    )

    assert omitted_response.status_code == 200
    assert omitted_response.json()["responsible_user_id"] == str(responsible_user.id)
    assert [item["id"] for item in omitted_response.json()["categories"]] == [
        str(category.id)
    ]
    assert clear_relationships_response.status_code == 200
    assert clear_relationships_response.json()["responsible_user_id"] is None
    assert clear_relationships_response.json()["categories"] == []


def test_delete_device_permissions_and_result(
    client: TestClient,
    normal_user_token_headers: dict[str, str],
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    category = create_random_device_category(db)
    device = create_random_device(db, category_ids=[category.id])

    normal_response = client.delete(
        devices_url(f"/{device.id}"),
        headers=normal_user_token_headers,
    )
    delete_response = client.request(
        "DELETE",
        devices_url(f"/{device.id}"),
        headers=superuser_token_headers,
        json={
            "reason_code": "data_error",
            "expected_version": device.version,
            "idempotency_key": "api-delete-permissions",
        },
    )

    assert normal_response.status_code == 403
    assert delete_response.status_code == 200
    assert delete_response.json()["device_id"] == str(device.id)
    assert crud.get_device(session=db, device_id=device.id) is None
    assert db.get(Device, device.id) is not None


def test_delete_device_not_found(
    client: TestClient,
    superuser_token_headers: dict[str, str],
) -> None:
    response = client.request(
        "DELETE",
        devices_url(f"/{uuid.uuid4()}"),
        headers=superuser_token_headers,
        json={
            "reason_code": "data_error",
            "expected_version": 1,
            "idempotency_key": "api-delete-not-found",
        },
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Device not found"
