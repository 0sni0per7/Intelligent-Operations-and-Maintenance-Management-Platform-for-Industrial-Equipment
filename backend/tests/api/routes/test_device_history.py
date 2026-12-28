import uuid
from datetime import UTC, datetime

from fastapi.testclient import TestClient
from pytest import MonkeyPatch
from sqlmodel import Session

from app.core.config import settings
from app.device_history.canonical import verify_snapshot_sha256
from app.device_history.models import DeviceHistoryRevision
from app.device_lifecycle import commands as lifecycle_commands
from app.device_lifecycle.models import DeviceStatusEvent
from app.main import app
from tests.utils.device import create_random_device


def history_url(device_id: str, entry_id: str | None = None) -> str:
    path = f"/devices/{device_id}/history"
    if entry_id is not None:
        path += f"/{entry_id}"
    return f"{settings.API_V1_STR}{path}"


def create_device(
    client: TestClient,
    headers: dict[str, str],
    code: str,
    *,
    category_ids: list[str] | None = None,
) -> dict[str, object]:
    response = client.post(
        f"{settings.API_V1_STR}/devices/",
        headers=headers,
        json={
            "device_code": code,
            "name": "History Device",
            "category_ids": category_ids or [],
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_create_and_update_create_immutable_revisions_with_signed_snapshot(
    client: TestClient,
    superuser_token_headers: dict[str, str],
) -> None:
    category = client.post(
        f"{settings.API_V1_STR}/device-categories/",
        headers=superuser_token_headers,
        json={"name": "History Category"},
    ).json()
    device = create_device(
        client,
        superuser_token_headers,
        "  Eq-AbC  ",
        category_ids=[category["id"]],
    )

    created = client.get(
        history_url(str(device["id"])),
        headers=superuser_token_headers,
    )
    assert created.status_code == 200
    created_item = created.json()["data"][0]
    assert created_item["entry_kind"] == "revision"
    assert created_item["operation_type"] == "device_created"
    assert created_item["device_version_after"] == 1

    created_detail = client.get(
        history_url(str(device["id"]), created_item["entry_id"]),
        headers=superuser_token_headers,
    )
    assert created_detail.status_code == 200
    detail = created_detail.json()
    assert detail["snapshot"]["device_code"] == "Eq-AbC"
    assert detail["snapshot"]["categories"][0]["name"] == "History Category"
    assert verify_snapshot_sha256(detail["snapshot"], detail["snapshot_sha256"])

    updated = client.put(
        f"{settings.API_V1_STR}/devices/{device['id']}",
        headers=superuser_token_headers,
        json={
            "device_code": "EQ-ABC",
            "name": "Renamed History Device",
            "expected_version": 1,
        },
    )
    assert updated.status_code == 200, updated.text

    revisions = client.get(
        history_url(str(device["id"])),
        headers=superuser_token_headers,
    ).json()["data"]
    assert [item["operation_type"] for item in revisions] == [
        "device_updated",
        "device_created",
    ]
    assert revisions[0]["changed_fields"] == ["device_code", "name"]
    assert revisions[1]["snapshot_sha256"] != revisions[0]["snapshot_sha256"]


def test_lifecycle_commands_link_domain_evidence_and_recycle_permissions(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    normal_user_token_headers: dict[str, str],
) -> None:
    device = create_device(client, superuser_token_headers, "History-Lifecycle")
    device_id = str(device["id"])

    status = client.post(
        f"{settings.API_V1_STR}/devices/{device_id}/status-transitions",
        headers=superuser_token_headers,
        json={
            "target_status": "in_service",
            "reason": "Ready for use",
            "expected_version": 1,
            "idempotency_key": f"history-status-{uuid.uuid4()}",
        },
    )
    assert status.status_code == 200, status.text
    deleted = client.request(
        "DELETE",
        f"{settings.API_V1_STR}/devices/{device_id}",
        headers=superuser_token_headers,
        json={
            "reason_code": "other",
            "reason_note": "History visibility test",
            "expected_version": status.json()["version"],
            "idempotency_key": f"history-delete-{uuid.uuid4()}",
        },
    )
    assert deleted.status_code == 200, deleted.text

    superuser_history = client.get(
        history_url(device_id),
        headers=superuser_token_headers,
    )
    assert superuser_history.status_code == 200
    data = superuser_history.json()["data"]
    assert [item["operation_type"] for item in data[:2]] == [
        "device_soft_deleted",
        "status_changed",
    ]
    assert all(item["entry_kind"] == "revision" for item in data)
    status_revision = data[1]
    status_detail = client.get(
        history_url(device_id, status_revision["entry_id"]),
        headers=superuser_token_headers,
    ).json()
    assert status_detail["evidence_links"][0]["evidence_type"] == "status_event"

    assert (
        client.get(
            history_url(device_id), headers=normal_user_token_headers
        ).status_code
        == 403
    )
    restored = client.post(
        f"{settings.API_V1_STR}/device-recycle-bin/{device_id}/restore",
        headers=superuser_token_headers,
        json={
            "expected_version": deleted.json()["device_version"],
            "idempotency_key": f"history-restore-{uuid.uuid4()}",
        },
    )
    assert restored.status_code == 200, restored.text
    assert (
        client.get(
            history_url(device_id), headers=normal_user_token_headers
        ).status_code
        == 200
    )


def test_cursor_pagination_filter_and_cursor_tamper(
    client: TestClient,
    superuser_token_headers: dict[str, str],
) -> None:
    device = create_device(client, superuser_token_headers, "History-Cursor")
    device_id = str(device["id"])
    client.put(
        f"{settings.API_V1_STR}/devices/{device_id}",
        headers=superuser_token_headers,
        json={"name": "Cursor Updated", "expected_version": 1},
    )
    client.post(
        f"{settings.API_V1_STR}/devices/{device_id}/status-transitions",
        headers=superuser_token_headers,
        json={
            "target_status": "maintenance",
            "reason": "Cursor status",
            "expected_version": 2,
            "idempotency_key": f"history-cursor-status-{uuid.uuid4()}",
        },
    )

    first = client.get(
        history_url(device_id),
        headers=superuser_token_headers,
        params={"limit": 2},
    ).json()
    assert len(first["data"]) == 2
    assert first["next_cursor"]
    second = client.get(
        history_url(device_id),
        headers=superuser_token_headers,
        params={"limit": 2, "cursor": first["next_cursor"]},
    ).json()
    all_ids = [item["entry_id"] for item in first["data"] + second["data"]]
    assert len(all_ids) == len(set(all_ids)) == 3

    filtered = client.get(
        history_url(device_id),
        headers=superuser_token_headers,
        params={"changed_field": "status"},
    ).json()["data"]
    assert [item["operation_type"] for item in filtered] == [
        "status_changed",
        "device_created",
    ]

    cursor = first["next_cursor"]
    replacement = "A" if cursor[-5] != "A" else "B"
    tampered = cursor[:-5] + replacement + cursor[-4:]
    assert (
        client.get(
            history_url(device_id),
            headers=superuser_token_headers,
            params={"cursor": tampered},
        ).status_code
        == 422
    )


def test_legacy_event_is_exposed_as_evidence_without_fake_snapshot(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    device = create_random_device(db, device_code="Legacy-Evidence")
    event = DeviceStatusEvent(
        device_id=device.id,
        from_status=None,
        to_status="maintenance",
        reason="Imported event evidence",
        actor_id=uuid.uuid4(),
        actor_snapshot="Legacy actor",
        version_before=1,
        version_after=2,
        occurred_at=datetime(2026, 12, 25, 7, 0, tzinfo=UTC),
        idempotency_key=f"legacy-evidence-{uuid.uuid4()}",
    )
    db.add(event)
    db.flush()

    response = client.get(
        history_url(str(device.id)),
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    item = response.json()["data"][0]
    assert item["entry_kind"] == "evidence"
    assert item["has_full_snapshot"] is False
    assert item["evidence_type"] == "status_event"

    detail = client.get(
        history_url(str(device.id), item["entry_id"]),
        headers=superuser_token_headers,
    ).json()
    assert detail["entry_kind"] == "evidence"
    assert detail["has_full_snapshot"] is False
    assert detail["evidence"]["to_status"] == "maintenance"
    assert "snapshot" not in detail


def test_snapshot_tamper_returns_stable_integrity_error(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    device = create_device(client, superuser_token_headers, "History-Tamper")
    item = client.get(
        history_url(str(device["id"])),
        headers=superuser_token_headers,
    ).json()["data"][0]
    revision = db.get(DeviceHistoryRevision, uuid.UUID(item["entry_id"]))
    assert revision is not None
    revision.snapshot = {**revision.snapshot, "name": "Tampered Name"}
    db.add(revision)
    db.flush()

    response = client.get(
        history_url(str(device["id"]), item["entry_id"]),
        headers=superuser_token_headers,
    )
    assert response.status_code == 500
    assert response.json()["detail"]["code"] == "HISTORY_SNAPSHOT_INTEGRITY_ERROR"


def test_retention_and_reason_corrections_create_nested_deletion_changes(
    client: TestClient,
    superuser_token_headers: dict[str, str],
) -> None:
    device = create_device(client, superuser_token_headers, "History-Deletion-Edit")
    device_id = str(device["id"])
    deleted = client.request(
        "DELETE",
        f"{settings.API_V1_STR}/devices/{device_id}",
        headers=superuser_token_headers,
        json={
            "reason_code": "data_error",
            "reason_note": "Initial reason",
            "expected_version": 1,
            "idempotency_key": f"history-edit-delete-{uuid.uuid4()}",
        },
    )
    retention = client.patch(
        f"{settings.API_V1_STR}/device-recycle-bin/{device_id}/retention",
        headers=superuser_token_headers,
        json={
            "retention_expires_at": "2038-01-01T00:00:00Z",
            "change_reason": "Extend retention",
            "expected_version": deleted.json()["device_version"],
            "idempotency_key": f"history-edit-retention-{uuid.uuid4()}",
        },
    )
    correction = client.post(
        f"{settings.API_V1_STR}/device-recycle-bin/{device_id}/reason-corrections",
        headers=superuser_token_headers,
        json={
            "corrected_reason_code": "other",
            "correction_note": "Corrected reason note",
            "expected_version": retention.json()["device_version"],
            "idempotency_key": f"history-edit-correct-{uuid.uuid4()}",
        },
    )
    assert correction.status_code == 200, correction.text

    history = client.get(
        history_url(device_id),
        headers=superuser_token_headers,
    ).json()["data"]
    assert [item["operation_type"] for item in history] == [
        "deletion_reason_corrected",
        "deletion_retention_adjusted",
        "device_soft_deleted",
        "device_created",
    ]
    assert "deletion_state.reason_note" in history[0]["changed_fields"]
    assert "deletion_state.retention_expires_at" in history[1]["changed_fields"]


def test_idempotent_replay_and_version_conflict_do_not_append_history(
    client: TestClient,
    superuser_token_headers: dict[str, str],
) -> None:
    device = create_device(client, superuser_token_headers, "History-Idempotent")
    device_id = str(device["id"])
    payload = {
        "target_status": "in_service",
        "reason": "Idempotent status",
        "expected_version": 1,
        "idempotency_key": f"history-idempotent-{uuid.uuid4()}",
    }
    first = client.post(
        f"{settings.API_V1_STR}/devices/{device_id}/status-transitions",
        headers=superuser_token_headers,
        json=payload,
    )
    replay = client.post(
        f"{settings.API_V1_STR}/devices/{device_id}/status-transitions",
        headers=superuser_token_headers,
        json=payload,
    )
    conflict = client.put(
        f"{settings.API_V1_STR}/devices/{device_id}",
        headers=superuser_token_headers,
        json={"name": "Stale update", "expected_version": 1},
    )
    assert first.status_code == replay.status_code == 200
    assert conflict.status_code == 409
    history = client.get(
        history_url(device_id),
        headers=superuser_token_headers,
    ).json()["data"]
    assert [item["operation_type"] for item in history] == [
        "status_changed",
        "device_created",
    ]


def test_history_write_failure_rolls_back_business_change(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    monkeypatch: MonkeyPatch,
) -> None:
    device = create_device(client, superuser_token_headers, "History-Rollback")
    device_id = str(device["id"])

    def fail_history_write(**kwargs: object) -> None:
        raise RuntimeError(f"Forced history failure: {len(kwargs)}")

    monkeypatch.setattr(
        lifecycle_commands,
        "append_device_history_revision",
        fail_history_write,
    )
    with TestClient(app, raise_server_exceptions=False) as failing_client:
        failed = failing_client.request(
            "DELETE",
            f"{settings.API_V1_STR}/devices/{device_id}",
            headers=superuser_token_headers,
            json={
                "reason_code": "data_error",
                "expected_version": 1,
                "idempotency_key": f"history-rollback-{uuid.uuid4()}",
            },
        )

    assert failed.status_code == 500
    assert (
        client.get(
            f"{settings.API_V1_STR}/devices/{device_id}",
            headers=superuser_token_headers,
        ).status_code
        == 200
    )
    history = client.get(
        history_url(device_id),
        headers=superuser_token_headers,
    ).json()["data"]
    assert [item["operation_type"] for item in history] == ["device_created"]
