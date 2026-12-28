from __future__ import annotations

import hashlib
import hmac
import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

SNAPSHOT_SCHEMA_VERSION = 1
SNAPSHOT_FIELD_ORDER = (
    "snapshot_schema_version",
    "device_id",
    "device_version",
    "device_code",
    "name",
    "model",
    "manufacturer",
    "location",
    "purchase_date",
    "commissioned_at",
    "notes",
    "status",
    "created_at",
    "responsible_user",
    "categories",
    "deletion_state",
)
RESPONSIBLE_USER_FIELD_ORDER = ("id", "display_name")
CATEGORY_FIELD_ORDER = ("id", "name", "description")
DELETION_STATE_FIELD_ORDER = (
    "cycle_number",
    "reason_code",
    "reason_note",
    "deleted_at",
    "retention_expires_at",
    "version",
)
CHANGE_EXCLUDED_FIELDS = {
    "snapshot_schema_version",
    "device_id",
    "device_version",
}
TOP_LEVEL_CHANGE_FIELDS = tuple(
    field for field in SNAPSHOT_FIELD_ORDER if field not in CHANGE_EXCLUDED_FIELDS
)
DELETION_CHANGE_FIELDS = tuple(
    f"deletion_state.{field}" for field in DELETION_STATE_FIELD_ORDER
)
ALLOWED_CHANGED_FIELDS = frozenset(
    (
        *(field for field in TOP_LEVEL_CHANGE_FIELDS if field != "deletion_state"),
        *DELETION_CHANGE_FIELDS,
    )
)


@dataclass(frozen=True)
class SnapshotChange:
    field_path: str
    change_type: str
    before_value: Any | None
    after_value: Any | None


def _ordered_mapping(
    source: Mapping[str, Any],
    fields: tuple[str, ...],
    name: str,
) -> dict[str, Any]:
    missing = [field for field in fields if field not in source]
    if missing:
        raise ValueError(f"{name} is missing fields: {', '.join(missing)}")
    return {field: source[field] for field in fields}


def canonicalize_snapshot(snapshot: Mapping[str, Any]) -> dict[str, Any]:
    ordered = _ordered_mapping(snapshot, SNAPSHOT_FIELD_ORDER, "snapshot")
    if ordered["snapshot_schema_version"] != SNAPSHOT_SCHEMA_VERSION:
        raise ValueError("Unsupported snapshot schema version")

    responsible = ordered["responsible_user"]
    if responsible is not None:
        if not isinstance(responsible, Mapping):
            raise ValueError("responsible_user must be an object or null")
        ordered["responsible_user"] = _ordered_mapping(
            responsible,
            RESPONSIBLE_USER_FIELD_ORDER,
            "responsible_user",
        )

    categories = ordered["categories"]
    if not isinstance(categories, list):
        raise ValueError("categories must be a list")
    normalized_categories = []
    for category in categories:
        if not isinstance(category, Mapping):
            raise ValueError("category must be an object")
        normalized_categories.append(
            _ordered_mapping(category, CATEGORY_FIELD_ORDER, "category")
        )
    ordered["categories"] = sorted(
        normalized_categories,
        key=lambda category: str(category["id"]),
    )

    deletion_state = ordered["deletion_state"]
    if deletion_state is not None:
        if not isinstance(deletion_state, Mapping):
            raise ValueError("deletion_state must be an object or null")
        ordered["deletion_state"] = _ordered_mapping(
            deletion_state,
            DELETION_STATE_FIELD_ORDER,
            "deletion_state",
        )
    return ordered


def canonical_snapshot_json(snapshot: Mapping[str, Any]) -> str:
    return json.dumps(
        canonicalize_snapshot(snapshot),
        ensure_ascii=False,
        separators=(",", ":"),
    )


def snapshot_sha256(snapshot: Mapping[str, Any]) -> str:
    return hashlib.sha256(canonical_snapshot_json(snapshot).encode("utf-8")).hexdigest()


def verify_snapshot_sha256(snapshot: Mapping[str, Any], expected: str) -> bool:
    return hmac.compare_digest(snapshot_sha256(snapshot), expected)


def _change_type(before: Any | None, after: Any | None, *, initial: bool) -> str:
    if initial:
        return "added"
    if before is None and after is not None:
        return "added"
    if before is not None and after is None:
        return "removed"
    return "changed"


def compute_snapshot_changes(
    previous: Mapping[str, Any] | None,
    current: Mapping[str, Any],
    *,
    initial: bool,
) -> list[SnapshotChange]:
    current_snapshot = canonicalize_snapshot(current)
    previous_snapshot = (
        canonicalize_snapshot(previous) if previous is not None else None
    )
    changes: list[SnapshotChange] = []
    for field in TOP_LEVEL_CHANGE_FIELDS:
        before = previous_snapshot[field] if previous_snapshot is not None else None
        after = current_snapshot[field]
        if (
            field == "deletion_state"
            and isinstance(before, Mapping)
            and isinstance(after, Mapping)
        ):
            for deletion_field in DELETION_STATE_FIELD_ORDER:
                before_value = before[deletion_field]
                after_value = after[deletion_field]
                if before_value != after_value:
                    changes.append(
                        SnapshotChange(
                            field_path=f"deletion_state.{deletion_field}",
                            change_type=_change_type(
                                before_value,
                                after_value,
                                initial=False,
                            ),
                            before_value=before_value,
                            after_value=after_value,
                        )
                    )
            continue
        if initial or before != after:
            changes.append(
                SnapshotChange(
                    field_path=field,
                    change_type=_change_type(before, after, initial=initial),
                    before_value=before,
                    after_value=after,
                )
            )
    return sorted(changes, key=lambda change: change.field_path)
