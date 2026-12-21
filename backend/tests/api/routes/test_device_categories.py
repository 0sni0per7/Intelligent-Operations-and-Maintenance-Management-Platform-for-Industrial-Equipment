import uuid

from fastapi.testclient import TestClient
from sqlmodel import Session

from app import crud
from app.core.config import settings
from tests.utils.device import (
    create_random_device,
    create_random_device_category,
)


def categories_url(path: str = "/") -> str:
    return f"{settings.API_V1_STR}/device-categories{path}"


def test_read_device_categories_requires_authentication(client: TestClient) -> None:
    response = client.get(categories_url())

    assert response.status_code == 401


def test_read_device_categories_as_normal_user(
    client: TestClient,
    normal_user_token_headers: dict[str, str],
    db: Session,
) -> None:
    create_random_device_category(db)
    create_random_device_category(db)

    response = client.get(
        categories_url(),
        headers=normal_user_token_headers,
        params={"skip": 0, "limit": 1},
    )

    assert response.status_code == 200
    assert len(response.json()["data"]) == 1
    assert response.json()["count"] >= 2


def test_create_device_category_requires_superuser(
    client: TestClient,
    normal_user_token_headers: dict[str, str],
) -> None:
    response = client.post(
        categories_url(),
        headers=normal_user_token_headers,
        json={"name": "Normal Category"},
    )

    assert response.status_code == 403


def test_create_device_category_as_superuser(
    client: TestClient,
    superuser_token_headers: dict[str, str],
) -> None:
    response = client.post(
        categories_url(),
        headers=superuser_token_headers,
        json={"name": "  API Category  ", "description": "Created through API"},
    )

    assert response.status_code == 200
    content = response.json()
    assert content["name"] == "API Category"
    assert content["description"] == "Created through API"


def test_create_duplicate_device_category_returns_conflict(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    create_random_device_category(db, name="Duplicate Category")

    response = client.post(
        categories_url(),
        headers=superuser_token_headers,
        json={"name": "  Duplicate Category  "},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Device category name already exists"


def test_read_device_category_detail_and_not_found(
    client: TestClient,
    normal_user_token_headers: dict[str, str],
    db: Session,
) -> None:
    category = create_random_device_category(db)

    response = client.get(
        categories_url(f"/{category.id}"),
        headers=normal_user_token_headers,
    )
    missing_response = client.get(
        categories_url(f"/{uuid.uuid4()}"),
        headers=normal_user_token_headers,
    )

    assert response.status_code == 200
    assert response.json()["id"] == str(category.id)
    assert missing_response.status_code == 404
    assert missing_response.json()["detail"] == "Device category not found"


def test_update_device_category_as_superuser(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    category = create_random_device_category(db)

    response = client.put(
        categories_url(f"/{category.id}"),
        headers=superuser_token_headers,
        json={"name": "Updated Category", "description": "Updated"},
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Updated Category"
    assert response.json()["description"] == "Updated"


def test_update_device_category_duplicate_name_returns_conflict(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    create_random_device_category(db, name="Existing API Category")
    category = create_random_device_category(db, name="Original API Category")

    response = client.put(
        categories_url(f"/{category.id}"),
        headers=superuser_token_headers,
        json={"name": "Existing API Category"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Device category name already exists"


def test_update_device_category_permissions_and_not_found(
    client: TestClient,
    normal_user_token_headers: dict[str, str],
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    category = create_random_device_category(db)

    normal_response = client.put(
        categories_url(f"/{category.id}"),
        headers=normal_user_token_headers,
        json={"name": "Not allowed"},
    )
    missing_response = client.put(
        categories_url(f"/{uuid.uuid4()}"),
        headers=superuser_token_headers,
        json={"name": "Missing"},
    )

    assert normal_response.status_code == 403
    assert missing_response.status_code == 404
    assert missing_response.json()["detail"] == "Device category not found"


def test_update_device_category_name_null_is_rejected_but_description_null_allowed(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    category = create_random_device_category(db)

    null_name_response = client.put(
        categories_url(f"/{category.id}"),
        headers=superuser_token_headers,
        json={"name": None},
    )
    null_description_response = client.put(
        categories_url(f"/{category.id}"),
        headers=superuser_token_headers,
        json={"description": None},
    )

    assert null_name_response.status_code == 422
    assert null_description_response.status_code == 200
    assert null_description_response.json()["description"] is None


def test_delete_unreferenced_device_category(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    category = create_random_device_category(db)

    response = client.delete(
        categories_url(f"/{category.id}"),
        headers=superuser_token_headers,
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Device category deleted successfully"
    assert crud.get_device_category(session=db, category_id=category.id) is None


def test_delete_device_category_permissions_and_not_found(
    client: TestClient,
    normal_user_token_headers: dict[str, str],
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    category = create_random_device_category(db)

    normal_response = client.delete(
        categories_url(f"/{category.id}"),
        headers=normal_user_token_headers,
    )
    missing_response = client.delete(
        categories_url(f"/{uuid.uuid4()}"),
        headers=superuser_token_headers,
    )

    assert normal_response.status_code == 403
    assert missing_response.status_code == 404
    assert missing_response.json()["detail"] == "Device category not found"


def test_delete_referenced_device_category_returns_conflict(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    category = create_random_device_category(db)
    create_random_device(db, category_ids=[category.id])

    response = client.delete(
        categories_url(f"/{category.id}"),
        headers=superuser_token_headers,
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Device category is still referenced by devices"
