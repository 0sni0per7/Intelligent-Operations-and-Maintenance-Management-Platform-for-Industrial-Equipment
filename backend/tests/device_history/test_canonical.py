from copy import deepcopy

from app.device_history.canonical import (
    canonical_snapshot_json,
    compute_snapshot_changes,
    snapshot_sha256,
    verify_snapshot_sha256,
)

SNAPSHOT = {
    "snapshot_schema_version": 1,
    "device_id": "00000000-0000-0000-0000-000000000001",
    "device_version": 3,
    "device_code": "Eq-AbC",
    "name": "示例设备",
    "model": None,
    "manufacturer": None,
    "location": "A区",
    "purchase_date": "2024-01-02",
    "commissioned_at": None,
    "notes": None,
    "status": "idle",
    "created_at": "2026-12-25T06:00:00.000000Z",
    "responsible_user": {
        "display_name": "张三",
        "id": "00000000-0000-0000-0000-000000000010",
    },
    "categories": [
        {
            "description": "说明",
            "name": "分类B",
            "id": "00000000-0000-0000-0000-000000000004",
        },
        {
            "name": "分类A",
            "id": "00000000-0000-0000-0000-000000000003",
            "description": None,
        },
    ],
    "deletion_state": None,
}

CANONICAL_JSON = (
    '{"snapshot_schema_version":1,"device_id":"00000000-0000-0000-0000-000000000001",'
    '"device_version":3,"device_code":"Eq-AbC","name":"示例设备","model":null,'
    '"manufacturer":null,"location":"A区","purchase_date":"2024-01-02",'
    '"commissioned_at":null,"notes":null,"status":"idle",'
    '"created_at":"2026-12-25T06:00:00.000000Z",'
    '"responsible_user":{"id":"00000000-0000-0000-0000-000000000010",'
    '"display_name":"张三"},"categories":['
    '{"id":"00000000-0000-0000-0000-000000000003","name":"分类A","description":null},'
    '{"id":"00000000-0000-0000-0000-000000000004","name":"分类B","description":"说明"}'
    '],"deletion_state":null}'
)


def test_snapshot_is_canonicalized_with_stable_field_and_category_order() -> None:
    assert canonical_snapshot_json(SNAPSHOT) == CANONICAL_JSON


def test_snapshot_digest_matches_fixed_vector_and_detects_tampering() -> None:
    digest = snapshot_sha256(SNAPSHOT)
    assert digest == "a8ddfce5733f9626ef7416a1c721bfe3b64161b25d3ca43f4f826018c8926b75"
    assert verify_snapshot_sha256(SNAPSHOT, digest) is True
    tampered = deepcopy(SNAPSHOT)
    tampered["device_code"] = "eq-abc"
    assert verify_snapshot_sha256(tampered, digest) is False


def test_initial_changes_include_all_business_fields_as_added() -> None:
    changes = compute_snapshot_changes(None, SNAPSHOT, initial=True)
    paths = {change.field_path for change in changes}
    assert {"device_code", "name", "status", "categories", "deletion_state"} <= paths
    assert "device_version" not in paths
    assert all(change.change_type == "added" for change in changes)


def test_changes_track_scalar_and_nested_deletion_fields() -> None:
    previous = deepcopy(SNAPSHOT)
    previous["deletion_state"] = {
        "cycle_number": 1,
        "reason_code": "data_error",
        "reason_note": "待修改",
        "deleted_at": "2026-12-25T06:01:00.000000Z",
        "retention_expires_at": "2036-12-23T06:01:00.000000Z",
        "version": 1,
    }
    current = deepcopy(previous)
    current["device_version"] = 4
    current["device_code"] = "Eq-ABC"
    current["deletion_state"]["reason_code"] = "other"
    current["deletion_state"]["reason_note"] = "更正原因"
    current["deletion_state"]["version"] = 2

    changes = compute_snapshot_changes(previous, current, initial=False)

    assert [(change.field_path, change.change_type) for change in changes] == [
        ("deletion_state.reason_code", "changed"),
        ("deletion_state.reason_note", "changed"),
        ("deletion_state.version", "changed"),
        ("device_code", "changed"),
    ]
