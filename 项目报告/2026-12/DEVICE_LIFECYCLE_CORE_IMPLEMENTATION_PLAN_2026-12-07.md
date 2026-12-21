# Device Lifecycle Core Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. This document does not authorize implementation by itself.

**Goal:** Implement the unblocked device lifecycle rules: case-sensitive device identity, optimistic record versioning, soft deletion and recycle-bin restoration, append-only status transitions, corrections, retention adjustment, and batch operations.

**Architecture:** Keep device persistence in the existing FastAPI/SQLModel application, but isolate lifecycle rules, tables, commands, queries, schemas, and API errors in a dedicated `app.device_lifecycle` package. Routes remain thin and call lifecycle commands; generic device CRUD cannot change status or physically delete a device.

**Tech Stack:** FastAPI, Python 3.14, SQLModel/SQLAlchemy, PostgreSQL, Alembic, Pytest, React 19, TypeScript, TanStack Query/Router/Table, Bun, Playwright.

**Spec:**

- `项目报告/2026-12/BUSINESS_BASELINE_CONFLICT_RESOLUTION_2026-12-04.md`
- `项目报告/2026-12/BR_001_005_IMPLEMENTATION_TRACEABILITY_MATRIX_2026-12-04.md`

**Implementation gate:** Do not run any task until the user explicitly authorizes implementation and selects the execution method. Current device code is a candidate implementation under BR-003.

## Global Constraints

- Device codes only trim leading and trailing whitespace; case is never folded.
- `EQ-01`, `eq-01`, and `Eq-01` are distinct device codes.
- New devices always start in `idle`; create and generic update requests reject a status field.
- Status transitions use only the BR-005 matrix; `scrapped` has no outgoing transition.
- Normal DELETE means soft deletion and creates a new `DeviceDeletionCycle`.
- Recycle-bin devices remain as Device rows, remain read-only, and keep their device-code identity reserved.
- Recycle-bin access, restore, retention adjustment, reason correction, device writes, and status transitions require a superuser.
- Every state-changing operation requires an idempotency key and optimistic version check.
- Soft delete, restore, retention changes, and status transitions append immutable event records.
- Ordinary list and detail APIs exclude devices with an active deletion cycle.
- The backend is authoritative for permissions, role restrictions, transitions, idempotency, and expected versions.
- No test may assert automatic uppercasing or immediate physical deletion.
- No implementation may remove user changes or write to production/development databases.
- No Git operation occurs unless the user authorizes it at execution time.

## Review Focus

- A mixed-case code is silently converted, or two codes differing only by case cannot coexist.
- A deleted device disappears from the table but its deletion cycle, reason, or restore state is incomplete.
- Recycle-bin devices become editable or can transition status before restoration.
- Concurrent updates both succeed despite sharing the same expected version.
- A generic update changes `status`, allowing matrix bypass.
- Batch operations either roll back successful peers or omit per-device errors.
- Old Day 6 tests accidentally keep the rejected uppercase/hard-delete behavior as a de facto specification.

---

## Scope And Dependency Split

### Included

- BR-001 rules R01-R14: deletion cycle, reasons, recycle-bin visibility, restore, repeat deletion, batch delete/restore.
- BR-002 rules R01-R10.
- BR-003 governance requirements.
- BR-005 rules R01-R11.

### Deferred

- BR-001 R15-R20: due hard-delete worker, safety gate, Outbox, retry/exception queue, audit delivery, and deletion-cycle history archive.
- BR-004 approval implementation.

The deferred work depends on implementation contracts not yet frozen:

- permanent device-history archive model;
- reliable audit sink and WORM boundary;
- transactional Outbox dispatcher;
- background worker deployment and lease/fencing model.

Do not add placeholder hard-delete endpoints. The current DELETE endpoint must become soft delete.

## File Map

### Create

- `backend/app/device_lifecycle/__init__.py` — package exports only.
- `backend/app/device_lifecycle/models.py` — deletion cycle, deletion event, status event tables.
- `backend/app/device_lifecycle/schemas.py` — lifecycle commands and public responses.
- `backend/app/device_lifecycle/rules.py` — pure status, reason, retention, and idempotency-payload rules.
- `backend/app/device_lifecycle/errors.py` — lifecycle domain exceptions.
- `backend/app/device_lifecycle/commands.py` — transactional write operations.
- `backend/app/device_lifecycle/queries.py` — recycle-bin and active-device queries.
- `backend/app/api/routes/device_recycle_bin.py` — recycle-bin APIs.
- `backend/app/api/routes/device_status.py` — status-transition API.
- `backend/app/alembic/versions/c9e8d7c6b5a4_make_device_code_case_sensitive.py` — removes uppercase-only CHECK.
- `backend/app/alembic/versions/d1f2e3a4b5c6_add_device_lifecycle_tables.py` — version column and lifecycle tables.
- `backend/tests/device_lifecycle/__init__.py`
- `backend/tests/device_lifecycle/test_rules.py`
- `backend/tests/device_lifecycle/test_schema.py`
- `backend/tests/device_lifecycle/test_commands.py`
- `backend/tests/device_lifecycle/test_queries.py`
- `backend/tests/api/routes/test_device_lifecycle.py`
- `backend/tests/api/routes/test_device_status.py`
- `frontend/src/components/Devices/deviceLifecycle.ts`
- `frontend/src/components/Devices/DeviceCreateDialog.tsx`
- `frontend/src/components/Devices/DeviceEditDialog.tsx`
- `frontend/src/components/Devices/DeviceDeleteDialog.tsx`
- `frontend/src/components/Devices/DeviceStatusDialog.tsx`
- `frontend/src/components/Devices/DeviceActionsMenu.tsx`
- `frontend/src/components/Devices/DeviceRecycleBinTable.tsx`
- `frontend/src/routes/_layout/devices.recycle-bin.tsx`
- `frontend/tests-bun/deviceLifecycle.test.ts`
- `frontend/tests/devices.lifecycle.real.spec.ts`

### Modify

- `compose.test.yml`
- `backend/.env.test.example`
- local ignored `backend/.env.test` (port only; never print credentials)
- `backend/tests/conftest.py`
- `backend/scripts/run_isolated_tests.py`
- `backend/tests/test_database_isolation.py`
- `backend/app/models.py`
- `backend/app/crud.py`
- `backend/app/errors.py`
- `backend/app/api/device_errors.py`
- `backend/app/api/routes/devices.py`
- `backend/app/api/main.py`
- `backend/app/alembic/env.py`
- `backend/tests/utils/device.py`
- `backend/tests/crud/test_device.py`
- `backend/tests/api/routes/test_devices.py`
- `backend/tests/api/test_openapi_contract.py`
- `frontend/src/routes/_layout/devices.tsx`
- `frontend/src/components/Devices/columns.tsx`
- `frontend/src/components/Devices/deviceOptions.ts`
- generated `frontend/src/client/sdk.gen.ts`
- generated `frontend/src/client/types.gen.ts`
- generated `frontend/src/client/index.ts`
- `frontend/src/routeTree.gen.ts`

## Interface Contracts

### Core Types

```python
class DeviceDeletionReason(StrEnum):
    SCRAPPED = "scrapped"
    ELIMINATED = "eliminated"
    DEACTIVATED = "deactivated"
    DUPLICATE_ENTRY = "duplicate_entry"
    DATA_ERROR = "data_error"
    OTHER = "other"


class DeviceDeletionEventType(StrEnum):
    DELETED = "deleted"
    REASON_CORRECTED = "reason_corrected"
    RETENTION_ADJUSTED = "retention_adjusted"
    RESTORED = "restored"


class DeviceDeletionCyclePublic(SQLModel):
    id: uuid.UUID
    device_id: uuid.UUID
    cycle_number: int
    reason_code: DeviceDeletionReason
    reason_note: str | None
    deleted_at: datetime
    retention_expires_at: datetime
    restored_at: datetime | None
    closed_at: datetime | None
    device_version: int


@dataclass(frozen=True)
class DeviceDeletionCommandResult:
    device: Device
    deletion_cycle: DeviceDeletionCycle
```

### Request And Response Schemas

```python
class DeviceSoftDeleteRequest(SQLModel):
    model_config = ConfigDict(extra="forbid")
    reason_code: DeviceDeletionReason
    reason_note: str | None = Field(default=None, max_length=2000)
    expected_version: int = Field(ge=1)
    idempotency_key: str = Field(min_length=8, max_length=128)


class DeviceRestoreRequest(SQLModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)
    idempotency_key: str = Field(min_length=8, max_length=128)


class DeviceRetentionUpdateRequest(SQLModel):
    model_config = ConfigDict(extra="forbid")
    retention_expires_at: datetime
    change_reason: str = Field(min_length=1, max_length=1000)
    expected_version: int = Field(ge=1)
    idempotency_key: str = Field(min_length=8, max_length=128)


class DeviceDeletionReasonCorrectionRequest(SQLModel):
    model_config = ConfigDict(extra="forbid")
    corrected_reason_code: DeviceDeletionReason
    correction_note: str = Field(min_length=1, max_length=1000)
    expected_version: int = Field(ge=1)
    idempotency_key: str = Field(min_length=8, max_length=128)


class DeviceStatusTransitionRequest(SQLModel):
    model_config = ConfigDict(extra="forbid")
    target_status: DeviceStatus
    reason: str = Field(min_length=1, max_length=1000)
    expected_version: int = Field(ge=1)
    idempotency_key: str = Field(min_length=8, max_length=128)


class BatchDeleteItem(DeviceSoftDeleteRequest):
    device_id: uuid.UUID


class BatchDeleteRequest(SQLModel):
    model_config = ConfigDict(extra="forbid")
    items: list[BatchDeleteItem] = Field(min_length=1, max_length=100)


class BatchRestoreItem(DeviceRestoreRequest):
    device_id: uuid.UUID


class BatchRestoreRequest(SQLModel):
    model_config = ConfigDict(extra="forbid")
    items: list[BatchRestoreItem] = Field(min_length=1, max_length=100)


class BatchOperationItemResult(SQLModel):
    device_id: uuid.UUID
    success: bool
    message: str
    device_code: str | None = None
    device_version: int | None = None


class BatchOperationResult(SQLModel):
    results: list[BatchOperationItemResult]
    succeeded: int
    failed: int


def to_deletion_cycle_public(
    result: DeviceDeletionCommandResult,
) -> DeviceDeletionCyclePublic: ...
```

`DeviceCreate` must not contain `status`; `DeviceUpdate` must contain required `expected_version` and must not contain `status`.

### Commands

All command functions accept an existing `Session`, validate permissions/state/idempotency, mutate using one caller-owned transaction, and do not commit internally.

```python
def soft_delete_device(
    *,
    session: Session,
    device_id: uuid.UUID,
    actor: User,
    command: DeviceSoftDeleteRequest,
    now: datetime | None = None,
) -> DeviceDeletionCommandResult: ...


def restore_device(
    *,
    session: Session,
    device_id: uuid.UUID,
    actor: User,
    command: DeviceRestoreRequest,
    now: datetime | None = None,
) -> Device: ...


def adjust_deletion_retention(
    *,
    session: Session,
    device_id: uuid.UUID,
    actor: User,
    command: DeviceRetentionUpdateRequest,
    now: datetime | None = None,
) -> DeviceDeletionCommandResult: ...


def correct_deletion_reason(
    *,
    session: Session,
    device_id: uuid.UUID,
    actor: User,
    command: DeviceDeletionReasonCorrectionRequest,
    now: datetime | None = None,
) -> DeviceDeletionCommandResult: ...


def transition_device_status(
    *,
    session: Session,
    device_id: uuid.UUID,
    actor: User,
    command: DeviceStatusTransitionRequest,
    now: datetime | None = None,
) -> Device: ...
```

### Queries

```python
@dataclass(frozen=True)
class RecycleBinEntry:
    device: Device
    deletion_cycle: DeviceDeletionCycle


def get_active_device(
    *, session: Session, device_id: uuid.UUID
) -> Device | None: ...


def list_recycle_bin(
    *,
    session: Session,
    skip: int = 0,
    limit: int = 100,
    device_code: str | None = None,
    reason_code: DeviceDeletionReason | None = None,
) -> tuple[list[RecycleBinEntry], int]: ...
```

### Routes

```text
GET    /api/v1/devices/
GET    /api/v1/devices/{device_id}
POST   /api/v1/devices/
PUT    /api/v1/devices/{device_id}
DELETE /api/v1/devices/{device_id}
POST   /api/v1/devices/{device_id}/status-transitions
POST   /api/v1/devices/batch-deletions

GET    /api/v1/device-recycle-bin/
POST   /api/v1/device-recycle-bin/{device_id}/restore
PATCH  /api/v1/device-recycle-bin/{device_id}/retention
POST   /api/v1/device-recycle-bin/{device_id}/reason-corrections
POST   /api/v1/device-recycle-bin/batch-restores
```

DELETE uses `DeviceSoftDeleteRequest` as its JSON body. No route performs hard delete.

Test URL helpers:

```python
def recycle_bin_url(path: str = "/") -> str:
    return f"{settings.API_V1_STR}/device-recycle-bin{path}"
```

### Error Mapping

| Domain error | HTTP |
|---|---:|
| `DeviceNotFound` | 404 |
| `ActiveDeletionCycleExists` | 409 |
| `DeletionCycleNotFound` | 404 |
| `DeviceVersionConflict` | 409 |
| `IdempotencyConflict` | 409 |
| `InvalidStatusTransition` | 409 |
| `DeviceInRecycleBin` | 409 |
| `DeviceNotInRecycleBin` | 409 |
| `InvalidDeletionReason` | 422 |
| `InvalidRetentionExpiry` | 422 |
| `DeletionReasonCorrectionInvalid` | 422 |

---

### Task 1: Move The Isolated Test Database To Port 55433

**Files:**

- Modify: `compose.test.yml`
- Modify: `backend/.env.test.example`
- Modify locally: `backend/.env.test`
- Modify: `backend/tests/conftest.py`
- Modify: `backend/scripts/run_isolated_tests.py`
- Test: `backend/tests/test_database_isolation.py`

**Interfaces:**

- Consumes: existing `TEST_DATABASE_URL`.
- Produces: `EXPECTED_TEST_IDENTITY = ("127.0.0.1", 55433, "app_test")`.

- [ ] **Step 1: Write the failing environment assertion**

```python
def test_test_database_uses_non_excluded_port() -> None:
    assert EXPECTED_TEST_IDENTITY == ("127.0.0.1", 55433, "app_test")
```

- [ ] **Step 2: Run it to verify it fails**

Run: `pytest backend/tests/test_database_isolation.py::test_test_database_uses_non_excluded_port -v`

Expected: FAIL because the current port is `5433`.

- [ ] **Step 3: Replace `5433` with `55433` in the isolated test configuration**

Change only the test database port. Do not modify the development database URL or print `.env.test` contents.

- [ ] **Step 4: Start and verify the isolated database**

Run:

```text
docker compose --env-file backend/.env.test -f compose.test.yml up -d --wait db-test
```

From `backend`, run:

```text
python scripts/run_isolated_tests.py test-db-port
```

Expected: database is reachable at `127.0.0.1:55433/app_test`; all collected tests pass or expose only the next task's expected failures.

- [ ] **Step 5: Commit**

```text
git add compose.test.yml backend/.env.test.example backend/tests/conftest.py backend/scripts/run_isolated_tests.py backend/tests/test_database_isolation.py
git commit -m "test: move isolated database to available port"
```

### Task 2: Make Device Codes Case-Sensitive End To End

**Files:**

- Modify: `backend/app/models.py`
- Create: `backend/app/alembic/versions/c9e8d7c6b5a4_make_device_code_case_sensitive.py`
- Modify: `backend/app/crud.py`
- Modify: `backend/tests/utils/device.py`
- Modify: `backend/tests/crud/test_device.py`
- Modify: `backend/tests/api/routes/test_devices.py`

**Interfaces:**

- Consumes: `normalize_device_code(value: str) -> str`.
- Produces: normalization uses `value.strip()` only; database no longer has the uppercase-only CHECK.

- [ ] **Step 1: Replace incorrect assertions with failing BR-002 tests**

```python
def test_device_codes_preserve_case_and_can_coexist(db: Session) -> None:
    upper = create_random_device(db, device_code="EQ-01")
    lower = create_random_device(db, device_code="eq-01")
    mixed = create_random_device(db, device_code="Eq-01")
    assert {upper.device_code, lower.device_code, mixed.device_code} == {
        "EQ-01", "eq-01", "Eq-01"
    }


def test_exact_device_code_conflicts_but_case_variants_do_not(db: Session) -> None:
    create_random_device(db, device_code="EQ-02")
    create_random_device(db, device_code="eq-02")
    with pytest.raises(DeviceCodeConflict):
        create_random_device(db, device_code="EQ-02")
```

Also update `BR002-T01`, `BR002-T02`, `BR002-T05`, and `BR002-T08` assertions from the trace matrix.

- [ ] **Step 2: Run tests to verify they fail**

```text
pytest backend/tests/crud/test_device.py -k "preserve_case or exact_device" -v
pytest backend/tests/api/routes/test_devices.py -k "case or duplicate" -v
```

Expected: tests fail because the current implementation uppercases values and the database CHECK rejects mixed case.

- [ ] **Step 3: Implement BR-002**

1. Change `normalize_device_code()` to `return value.strip()`.
2. Create migration `c9e8d7c6b5a4` with down revision `b7d4e9f2a1c3`.
3. In `upgrade()`, drop `ck_device_code_normalized`.
4. Keep `ck_device_code_nonblank` and `ix_device_device_code`.
5. In `downgrade()`, restore the uppercase CHECK only after asserting no mixed-case data exists; otherwise raise with a clear message.
6. Update exact-query and conflict assertions.

- [ ] **Step 4: Run migration and identity tests**

```text
python -m alembic upgrade head
pytest backend/tests/crud/test_device.py -k "code" -v
pytest backend/tests/api/routes/test_devices.py -k "case or duplicate or filter" -v
```

Expected: all selected tests pass.

- [ ] **Step 5: Commit**

```text
git add backend/app/models.py backend/app/alembic/versions/c9e8d7c6b5a4_make_device_code_case_sensitive.py backend/app/crud.py backend/tests/utils/device.py backend/tests/crud/test_device.py backend/tests/api/routes/test_devices.py
git commit -m "feat: preserve device code case"
```

### Task 3: Add Lifecycle Tables And Device Record Versions

**Files:**

- Create: `backend/app/device_lifecycle/__init__.py`
- Create: `backend/app/device_lifecycle/models.py`
- Create: `backend/app/alembic/versions/d1f2e3a4b5c6_add_device_lifecycle_tables.py`
- Modify: `backend/app/models.py`
- Modify: `backend/app/alembic/env.py`
- Test: `backend/tests/device_lifecycle/test_schema.py`

**Interfaces:**

- Produces: `Device.version: int`.
- Produces: `DeviceDeletionCycle`, `DeviceDeletionEvent`, and `DeviceStatusEvent` SQLModel tables.
- Produces: active-cycle uniqueness and event idempotency uniqueness.

- [ ] **Step 1: Write failing schema tests**

```python
def add_lifecycle_test_cycle(
    db: Session,
    device_id: uuid.UUID,
) -> DeviceDeletionCycle:
    cycle = DeviceDeletionCycle(
        device_id=device_id,
        cycle_number=1,
        deleted_at=datetime.now(UTC),
        deleted_by_id=uuid.uuid4(),
        deleted_by_snapshot="test user",
        reason_code=DeviceDeletionReason.DATA_ERROR.value,
        retention_expires_at=datetime.now(UTC) + timedelta(days=3650),
        version=1,
    )
    db.add(cycle)
    db.flush()
    return cycle


def test_device_defaults_to_version_one(db: Session) -> None:
    device = create_random_device(db)
    assert device.version == 1


def test_only_one_active_deletion_cycle_is_allowed(db: Session) -> None:
    device = create_random_device(db)
    add_lifecycle_test_cycle(db, device.id)
    with pytest.raises(IntegrityError):
        add_lifecycle_test_cycle(db, device.id)


def test_lifecycle_event_idempotency_keys_are_unique(db: Session) -> None:
    device = create_random_device(db)
    cycle = add_lifecycle_test_cycle(db, device.id)
    first = DeviceDeletionEvent(
        deletion_cycle_id=cycle.id,
        device_id=device.id,
        event_type=DeviceDeletionEventType.DELETED.value,
        actor_id=uuid.uuid4(),
        actor_snapshot="test user",
        idempotency_key="duplicate-lifecycle-event",
        created_at=datetime.now(UTC),
    )
    db.add(first)
    db.flush()
    db.add(
        first.model_copy(
            update={"id": uuid.uuid4()},
        )
    )
    with pytest.raises(IntegrityError):
        db.flush()
```

- [ ] **Step 2: Run schema tests to verify they fail**

```text
pytest backend/tests/device_lifecycle/test_schema.py -v
```

Expected: import/model failures and missing `Device.version`.

- [ ] **Step 3: Implement models and migration**

`DeviceDeletionCycle` must include:

- `id: UUID`;
- opaque `device_id: UUID` with index and no cascading Device FK;
- `cycle_number: int`;
- `deleted_at`, `deleted_by_id`, `deleted_by_snapshot`;
- `reason_code`, `reason_note`;
- `retention_expires_at`;
- `restored_at`, `closed_at`;
- `version`.

Constraints:

- unique `(device_id, cycle_number)`;
- partial unique index on `device_id WHERE closed_at IS NULL`;
- `retention_expires_at > deleted_at`;
- reason enum CHECK;
- `reason_note` required when `reason_code = 'other'`.

`DeviceDeletionEvent` must include:

- `id`, `deletion_cycle_id`, opaque `device_id`;
- `event_type`;
- before/after reason and retention values;
- actor ID/snapshot, `created_at`, `idempotency_key`;
- unique `idempotency_key`.

`DeviceStatusEvent` must include:

- `id`, opaque `device_id`;
- nullable `from_status`, non-null `to_status`;
- `reason`, actor ID/snapshot;
- `version_before`, `version_after`, `occurred_at`, `idempotency_key`;
- unique `idempotency_key`.

Add `Device.version` as non-null integer with server default `1`. Import lifecycle models in `alembic/env.py`.

- [ ] **Step 4: Run migration and schema tests**

```text
python -m alembic upgrade head
pytest backend/tests/device_lifecycle/test_schema.py -v
```

Expected: all schema tests pass.

- [ ] **Step 5: Commit**

```text
git add backend/app/device_lifecycle/__init__.py backend/app/device_lifecycle/models.py backend/app/alembic/versions/d1f2e3a4b5c6_add_device_lifecycle_tables.py backend/app/models.py backend/app/alembic/env.py backend/tests/device_lifecycle/test_schema.py
git commit -m "feat: add device lifecycle persistence"
```

### Task 4: Implement Pure Lifecycle Rules And Errors

**Files:**

- Create: `backend/app/device_lifecycle/rules.py`
- Create: `backend/app/device_lifecycle/errors.py`
- Test: `backend/tests/device_lifecycle/test_rules.py`

**Interfaces:**

```python
def allowed_status_targets(current: DeviceStatus) -> tuple[DeviceStatus, ...]: ...
def validate_status_transition(
    current: DeviceStatus,
    target: DeviceStatus,
    *,
    in_recycle_bin: bool,
) -> None: ...
def validate_deletion_reason(
    reason_code: DeviceDeletionReason,
    reason_note: str | None,
) -> None: ...
def calculate_retention_expiry(
    deleted_at: datetime,
    retention_days: int,
) -> datetime: ...
```

- [ ] **Step 1: Write table-driven failing tests**

```python
@pytest.mark.parametrize(
    ("current", "target"),
    [
        (DeviceStatus.idle, DeviceStatus.in_service),
        (DeviceStatus.in_service, DeviceStatus.maintenance),
        (DeviceStatus.maintenance, DeviceStatus.idle),
        (DeviceStatus.out_of_service, DeviceStatus.retired),
        (DeviceStatus.retired, DeviceStatus.scrapped),
    ],
)
def test_allowed_status_transitions(current, target) -> None:
    validate_status_transition(current, target, in_recycle_bin=False)


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (DeviceStatus.idle, DeviceStatus.scrapped),
        (DeviceStatus.in_service, DeviceStatus.scrapped),
        (DeviceStatus.scrapped, DeviceStatus.out_of_service),
    ],
)
def test_rejected_status_transitions(current, target) -> None:
    with pytest.raises(InvalidStatusTransition):
        validate_status_transition(current, target, in_recycle_bin=False)
```

Also cover `BR005-T04` and `BR001-T02`.

- [ ] **Step 2: Run tests to verify they fail**

```text
pytest backend/tests/device_lifecycle/test_rules.py -v
```

Expected: module import failure.

- [ ] **Step 3: Implement the exact BR-005 matrix and deletion-reason validation**

Use the matrix from the traceability document unchanged. Any transition not listed raises `InvalidStatusTransition`. Recycle-bin state fails before matrix evaluation. `other` requires nonblank `reason_note`.

- [ ] **Step 4: Run tests**

```text
pytest backend/tests/device_lifecycle/test_rules.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```text
git add backend/app/device_lifecycle/rules.py backend/app/device_lifecycle/errors.py backend/tests/device_lifecycle/test_rules.py
git commit -m "feat: define device lifecycle rules"
```

### Task 5: Enforce Default Idle Status And Optimistic Versions

**Files:**

- Modify: `backend/app/models.py`
- Modify: `backend/app/crud.py`
- Modify: `backend/tests/utils/device.py`
- Modify: `backend/tests/crud/test_device.py`
- Modify: `backend/tests/api/routes/test_devices.py`
- Modify: `backend/tests/api/test_openapi_contract.py`

**Interfaces:**

- `DeviceCreate` has no `status` or `version` field.
- `DeviceUpdate` has no `status` and requires `expected_version: int`.
- `DevicePublic.version: int` is required.
- `crud.create_device()` always sets `status=DeviceStatus.idle`.
- `crud.update_device()` rejects stale `expected_version`, updates fields, increments version by one.

- [ ] **Step 1: Write failing contract/version tests**

```python
def test_create_rejects_status_field(client, superuser_token_headers) -> None:
    response = client.post(
        devices_url(),
        headers=superuser_token_headers,
        json={"device_code": "EQ-IDLE", "name": "Device", "status": "maintenance"},
    )
    assert response.status_code == 422


def test_generic_update_rejects_status_field(client, superuser_token_headers, db) -> None:
    device = create_random_device(db)
    response = client.put(
        devices_url(f"/{device.id}"),
        headers=superuser_token_headers,
        json={"expected_version": device.version, "status": "scrapped"},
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
```

- [ ] **Step 2: Run tests to verify they fail**

```text
pytest backend/tests/api/routes/test_devices.py -k "status_field or version" -v
pytest backend/tests/api/test_openapi_contract.py -v
```

Expected: current create/update accepts status and has no version conflict behavior.

- [ ] **Step 3: Refactor create/update contracts**

1. Split common writable fields from the table-only `status` field.
2. Make `DeviceCreate` and `DeviceUpdate` reject unknown fields using `ConfigDict(extra="forbid")`.
3. Set new devices to `idle` in the create command.
4. Require `expected_version` in `DeviceUpdate`.
5. In `update_device()`, lock the Device row, compare version, apply fields, and increment version.
6. Exclude `expected_version` from persisted model updates.
7. Add `version` to `DevicePublic`.

- [ ] **Step 4: Run CRUD/API/OpenAPI tests**

```text
pytest backend/tests/crud/test_device.py -v
pytest backend/tests/api/routes/test_devices.py -v
pytest backend/tests/api/test_openapi_contract.py -v
```

Expected: PASS after all old tests are updated to BR-002/BR-005 semantics.

- [ ] **Step 5: Commit**

```text
git add backend/app/models.py backend/app/crud.py backend/tests/utils/device.py backend/tests/crud/test_device.py backend/tests/api/routes/test_devices.py backend/tests/api/test_openapi_contract.py
git commit -m "feat: enforce device status and version contracts"
```

### Task 6: Implement Soft Delete, Recycle-Bin Queries, Restore, Retention, And Reason Correction

**Files:**

- Create: `backend/app/device_lifecycle/schemas.py`
- Create: `backend/app/device_lifecycle/commands.py`
- Create: `backend/app/device_lifecycle/queries.py`
- Modify: `backend/app/core/config.py`
- Modify: `backend/app/crud.py`
- Test: `backend/tests/device_lifecycle/test_commands.py`
- Test: `backend/tests/device_lifecycle/test_queries.py`

**Interfaces:**

Add:

```python
DEVICE_DELETION_RETENTION_DAYS: int = 3650
```

to `Settings`.

Commands follow the signatures in the Interface Contracts section. `queries.list_recycle_bin()` returns:

```python
tuple[list[RecycleBinEntry], int]
```

where `RecycleBinEntry` contains one Device and its active `DeviceDeletionCycle`.

- [ ] **Step 1: Write failing BR-001 command/query tests**

```python
def test_soft_delete_creates_cycle_and_preserves_device(db: Session, superuser: User) -> None:
    device = create_random_device(db, device_code="Eq-Delete")
    result = soft_delete_device(
        session=db,
        device_id=device.id,
        actor=superuser,
        command=DeviceSoftDeleteRequest(
            reason_code=DeviceDeletionReason.DATA_ERROR,
            expected_version=device.version,
            idempotency_key="delete-eq-1",
        ),
    )
    assert db.get(Device, device.id) is not None
    assert result.deletion_cycle.device_id == device.id
    assert result.deletion_cycle.closed_at is None


def test_soft_deleted_device_is_only_in_recycle_bin(
    db: Session,
    superuser: User,
) -> None:
    device = create_random_device(db)
    soft_delete_device(
        session=db,
        device_id=device.id,
        actor=superuser,
        command=DeviceSoftDeleteRequest(
            reason_code=DeviceDeletionReason.ELIMINATED,
            expected_version=device.version,
            idempotency_key="delete-visible-only-in-bin",
        ),
    )
    active_devices, active_count = crud.list_devices(session=db)
    recycle_entries, recycle_count = list_recycle_bin(session=db)
    assert all(item.id != device.id for item in active_devices)
    assert active_count == 0
    assert [entry.device.id for entry in recycle_entries] == [device.id]
    assert recycle_count == 1


def test_restore_closes_cycle_and_preserves_status(
    db: Session,
    superuser: User,
) -> None:
    device = create_random_device(db, status=DeviceStatus.maintenance)
    deletion = soft_delete_device(
        session=db,
        device_id=device.id,
        actor=superuser,
        command=DeviceSoftDeleteRequest(
            reason_code=DeviceDeletionReason.DEACTIVATED,
            expected_version=device.version,
            idempotency_key="delete-before-restore",
        ),
    )
    db.refresh(device)
    restored = restore_device(
        session=db,
        device_id=device.id,
        actor=superuser,
        command=DeviceRestoreRequest(
            expected_version=device.version,
            idempotency_key="restore-maintenance-device",
        ),
    )
    db.refresh(deletion.deletion_cycle)
    assert restored.status == DeviceStatus.maintenance
    assert deletion.deletion_cycle.closed_at is not None
    assert deletion.deletion_cycle.restored_at is not None


def test_reason_correction_is_append_only(
    db: Session,
    superuser: User,
) -> None:
    device = create_random_device(db)
    deletion = soft_delete_device(
        session=db,
        device_id=device.id,
        actor=superuser,
        command=DeviceSoftDeleteRequest(
            reason_code=DeviceDeletionReason.DATA_ERROR,
            expected_version=device.version,
            idempotency_key="delete-before-correction",
        ),
    )
    db.refresh(device)
    corrected = correct_deletion_reason(
        session=db,
        device_id=device.id,
        actor=superuser,
        command=DeviceDeletionReasonCorrectionRequest(
            corrected_reason_code=DeviceDeletionReason.SCRAPPED,
            correction_note="The device had reached end of life.",
            expected_version=device.version,
            idempotency_key="correct-deletion-reason",
        ),
    )
    events = list(
        db.exec(
            select(DeviceDeletionEvent)
            .where(
                DeviceDeletionEvent.deletion_cycle_id
                == deletion.deletion_cycle.id
            )
            .order_by(DeviceDeletionEvent.created_at)
        ).all()
    )
    assert [event.event_type for event in events] == [
        DeviceDeletionEventType.DELETED.value,
        DeviceDeletionEventType.REASON_CORRECTED.value,
    ]
    assert events[0].reason_code == DeviceDeletionReason.DATA_ERROR.value
    assert corrected.deletion_cycle.reason_code == DeviceDeletionReason.SCRAPPED.value
```

Map the full expected assertions from `BR001-T01` through `BR001-T14` where applicable.

- [ ] **Step 2: Run tests to verify they fail**

```text
pytest backend/tests/device_lifecycle/test_commands.py -v
pytest backend/tests/device_lifecycle/test_queries.py -v
```

Expected: missing imports/models.

- [ ] **Step 3: Implement commands and queries**

1. `soft_delete_device()` locks Device, rejects active deletion, validates reason/version, allocates the next cycle number, writes cycle and deletion event, increments Device version, and flushes.
2. `restore_device()` locks Device and active cycle, closes the cycle, writes a restore event, increments Device version, and preserves `status`.
3. `adjust_deletion_retention()` validates future expiry and version, updates the cycle projection, appends an event, and increments Device version.
4. `correct_deletion_reason()` validates the corrected reason, updates the cycle projection, appends a correction event while preserving the original deletion event, and increments Device version.
5. Any repeated idempotency key returns the original result when payload matches; mismatched payload raises `IdempotencyConflict`.
6. Normal device list/detail lookups exclude active deletion cycles. Recycle queries only return active cycles.

- [ ] **Step 4: Run command/query tests**

```text
pytest backend/tests/device_lifecycle/test_commands.py -v
pytest backend/tests/device_lifecycle/test_queries.py -v
pytest backend/tests/crud/test_device.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```text
git add backend/app/device_lifecycle/schemas.py backend/app/device_lifecycle/commands.py backend/app/device_lifecycle/queries.py backend/app/core/config.py backend/app/crud.py backend/tests/device_lifecycle/test_commands.py backend/tests/device_lifecycle/test_queries.py
git commit -m "feat: implement soft delete and recycle bin"
```

### Task 7: Expose Device Lifecycle APIs

**Files:**

- Modify: `backend/app/api/routes/devices.py`
- Create: `backend/app/api/routes/device_recycle_bin.py`
- Modify: `backend/app/api/main.py`
- Modify: `backend/app/errors.py`
- Modify: `backend/app/api/device_errors.py`
- Modify: `backend/tests/api/routes/test_devices.py`
- Test: `backend/tests/api/routes/test_device_lifecycle.py`

**Interfaces:**

Use the routes and error mapping listed in Interface Contracts. All endpoints return explicit response models and OpenAPI error responses.

- [ ] **Step 1: Write failing API tests**

```python
def test_delete_device_is_soft_delete(client, superuser_token_headers, db) -> None:
    device = create_random_device(db)
    response = client.request(
        "DELETE",
        devices_url(f"/{device.id}"),
        headers=superuser_token_headers,
        json={
            "reason_code": "data_error",
            "expected_version": device.version,
            "idempotency_key": "api-soft-delete-1",
        },
    )
    assert response.status_code == 200
    assert db.get(Device, device.id) is not None


def test_normal_user_cannot_access_recycle_bin(
    client: TestClient,
    normal_user_token_headers: dict[str, str],
) -> None:
    response = client.get(
        recycle_bin_url(),
        headers=normal_user_token_headers,
    )
    assert response.status_code == 403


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
            "reason_code": "deactivated",
            "expected_version": device.version,
            "idempotency_key": "api-delete-before-retention",
        },
    )
    assert delete_response.status_code == 200
    cycle = delete_response.json()
    retention_response = client.patch(
        recycle_bin_url(f"/{device.id}/retention"),
        headers=superuser_token_headers,
        json={
            "retention_expires_at": "2036-12-07T00:00:00Z",
            "change_reason": "Extended by legal review.",
            "expected_version": cycle["device_version"],
            "idempotency_key": "api-adjust-retention",
        },
    )
    assert retention_response.status_code == 200
    restore_response = client.post(
        recycle_bin_url(f"/{device.id}/restore"),
        headers=superuser_token_headers,
        json={
            "expected_version": retention_response.json()["device_version"],
            "idempotency_key": "api-restore-device",
        },
    )
    assert restore_response.status_code == 200
    assert restore_response.json()["id"] == str(device.id)
```

Include permission, not-found, stale-version, idempotency, and reason-correction cases.

- [ ] **Step 2: Run tests to verify they fail**

```text
pytest backend/tests/api/routes/test_device_lifecycle.py -v
```

Expected: routes missing and DELETE still hard-deletes.

- [ ] **Step 3: Implement routes and error mapping**

1. Change DELETE to accept `DeviceSoftDeleteRequest`, call `soft_delete_device()`, and commit.
2. Add recycle-bin query, restore, retention, and reason-correction routes.
3. Ensure normal detail/list return 404 for deleted Device identities.
4. Add explicit 401/403/404/409/422 response declarations.
5. Define `/devices/batch-deletions` before `/devices/{device_id}` so FastAPI does not parse the static path as a UUID.
6. Convert deletion command results with `to_deletion_cycle_public()` so responses include the incremented `device_version`.

- [ ] **Step 4: Run API tests**

```text
pytest backend/tests/api/routes/test_device_lifecycle.py -v
pytest backend/tests/api/routes/test_devices.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```text
git add backend/app/api/routes/devices.py backend/app/api/routes/device_recycle_bin.py backend/app/api/main.py backend/app/errors.py backend/app/api/device_errors.py backend/tests/api/routes/test_device_lifecycle.py backend/tests/api/routes/test_devices.py
git commit -m "feat: expose device recycle bin APIs"
```

### Task 8: Implement Controlled Status Transitions

**Files:**

- Modify: `backend/app/device_lifecycle/schemas.py`
- Modify: `backend/app/device_lifecycle/commands.py`
- Create: `backend/app/api/routes/device_status.py`
- Modify: `backend/app/api/main.py`
- Modify: `backend/app/api/device_errors.py`
- Test: `backend/tests/device_lifecycle/test_commands.py`
- Test: `backend/tests/api/routes/test_device_status.py`

**Interfaces:**

- Produces `transition_device_status()` as defined in Interface Contracts.
- Produces `POST /api/v1/devices/{device_id}/status-transitions`.
- Produces immutable `DeviceStatusEvent`.

- [ ] **Step 1: Write failing command/API tests**

```python
def test_valid_status_transition_appends_event(
    db: Session,
    superuser: User,
) -> None:
    device = create_random_device(db)
    updated = transition_device_status(
        session=db,
        device_id=device.id,
        actor=superuser,
        command=DeviceStatusTransitionRequest(
            target_status=DeviceStatus.in_service,
            reason="Commissioned for production.",
            expected_version=device.version,
            idempotency_key="status-idle-to-service",
        ),
    )
    assert updated.status == DeviceStatus.in_service
    assert db.exec(
        select(DeviceStatusEvent).where(
            DeviceStatusEvent.idempotency_key == "status-idle-to-service"
        )
    ).one().from_status == DeviceStatus.idle


def test_recycle_bin_device_cannot_transition_status(
    db: Session,
    superuser: User,
) -> None:
    device = create_random_device(db)
    soft_delete_device(
        session=db,
        device_id=device.id,
        actor=superuser,
        command=DeviceSoftDeleteRequest(
            reason_code=DeviceDeletionReason.DEACTIVATED,
            expected_version=device.version,
            idempotency_key="delete-before-status-transition",
        ),
    )
    with pytest.raises(DeviceInRecycleBin):
        transition_device_status(
            session=db,
            device_id=device.id,
            actor=superuser,
            command=DeviceStatusTransitionRequest(
                target_status=DeviceStatus.in_service,
                reason="Attempted while deleted.",
                expected_version=device.version + 1,
                idempotency_key="status-on-deleted-device",
            ),
        )


def test_scrapped_is_terminal(
    db: Session,
    superuser: User,
) -> None:
    device = create_random_device(db, status=DeviceStatus.retired)
    scrapped = transition_device_status(
        session=db,
        device_id=device.id,
        actor=superuser,
        command=DeviceStatusTransitionRequest(
            target_status=DeviceStatus.scrapped,
            reason="End of life.",
            expected_version=device.version,
            idempotency_key="retired-to-scrapped",
        ),
    )
    with pytest.raises(InvalidStatusTransition):
        transition_device_status(
            session=db,
            device_id=device.id,
            actor=superuser,
            command=DeviceStatusTransitionRequest(
                target_status=DeviceStatus.out_of_service,
                reason="Invalid revival.",
                expected_version=scrapped.version,
                idempotency_key="scrapped-to-out-of-service",
            ),
        )
```

Include `BR005-T01` through `BR005-T11`.

- [ ] **Step 2: Run tests to verify they fail**

```text
pytest backend/tests/device_lifecycle/test_commands.py -k status -v
pytest backend/tests/api/routes/test_device_status.py -v
```

Expected: missing route/model behavior.

- [ ] **Step 3: Implement status command and API**

1. Lock Device row.
2. Check active deletion cycle.
3. Compare `expected_version`.
4. Validate idempotency key.
5. Apply the BR-005 matrix.
6. Require reason for non-`idle` targets.
7. Append `DeviceStatusEvent`.
8. Increment Device version.
9. Commit only in the route.

- [ ] **Step 4: Run tests**

```text
pytest backend/tests/device_lifecycle/test_commands.py -k status -v
pytest backend/tests/api/routes/test_device_status.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```text
git add backend/app/device_lifecycle/schemas.py backend/app/device_lifecycle/commands.py backend/app/api/routes/device_status.py backend/app/api/main.py backend/app/api/device_errors.py backend/tests/device_lifecycle/test_commands.py backend/tests/api/routes/test_device_status.py
git commit -m "feat: add controlled device status transitions"
```

### Task 9: Implement Batch Soft Delete And Restore

**Files:**

- Modify: `backend/app/device_lifecycle/schemas.py`
- Modify: `backend/app/device_lifecycle/commands.py`
- Modify: `backend/app/api/routes/devices.py`
- Modify: `backend/app/api/routes/device_recycle_bin.py`
- Test: `backend/tests/api/routes/test_device_lifecycle.py`

**Interfaces:**

- Consumes `BatchDeleteRequest`, `BatchRestoreRequest`, `BatchOperationItemResult`, and `BatchOperationResult` from `schemas.py`.
- Produces `POST /api/v1/devices/batch-deletions`.
- Produces `POST /api/v1/device-recycle-bin/batch-restores`.

Each batch item includes its own reason/version/idempotency key. A failed item does not roll back successful peers.

- [ ] **Step 1: Write failing partial-success tests**

```python
def test_batch_soft_delete_reports_per_device_results(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    first = create_random_device(db)
    second = create_random_device(db)
    payload = {
        "items": [
            {
                "device_id": str(first.id),
                "reason_code": "eliminated",
                "expected_version": first.version,
                "idempotency_key": "batch-delete-first",
            },
            {
                "device_id": str(second.id),
                "reason_code": "data_error",
                "expected_version": second.version + 99,
                "idempotency_key": "batch-delete-second",
            },
        ]
    }
    response = client.post(
        devices_url("/batch-deletions"),
        headers=superuser_token_headers,
        json=payload,
    )
    assert response.status_code == 200
    assert response.json()["succeeded"] == 1
    assert response.json()["failed"] == 1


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
                "reason_code": "deactivated",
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
```

- [ ] **Step 2: Run tests to verify they fail**

```text
pytest backend/tests/api/routes/test_device_lifecycle.py -k batch -v
```

Expected: routes missing.

- [ ] **Step 3: Implement per-item savepoint transactions**

For each item:

1. open `session.begin_nested()`;
2. invoke the single-device command;
3. flush;
4. release savepoint;
5. catch domain errors outside the savepoint, record failure, and continue;
6. commit only successful item savepoints as each result is completed.

Never use one outer all-or-nothing transaction for the batch.

- [ ] **Step 4: Run batch tests**

```text
pytest backend/tests/api/routes/test_device_lifecycle.py -k batch -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```text
git add backend/app/device_lifecycle/schemas.py backend/app/device_lifecycle/commands.py backend/app/api/routes/devices.py backend/app/api/routes/device_recycle_bin.py backend/tests/api/routes/test_device_lifecycle.py
git commit -m "feat: add device batch delete and restore"
```

### Task 10: Regenerate Client And Add Device Write UI

**Files:**

- Modify generated Client files under `frontend/src/client/`
- Create: `frontend/src/components/Devices/deviceLifecycle.ts`
- Create: `frontend/src/components/Devices/DeviceCreateDialog.tsx`
- Create: `frontend/src/components/Devices/DeviceEditDialog.tsx`
- Create: `frontend/src/components/Devices/DeviceDeleteDialog.tsx`
- Create: `frontend/src/components/Devices/DeviceActionsMenu.tsx`
- Modify: `frontend/src/components/Devices/columns.tsx`
- Modify: `frontend/src/routes/_layout/devices.tsx`
- Test: `frontend/tests-bun/deviceLifecycle.test.ts`

**Interfaces:**

- `deviceLifecycle.ts` exports:

```typescript
export function allowedStatusTargets(current: DeviceStatus): DeviceStatus[]
export function newIdempotencyKey(): string
export function isCaseSensitiveCodeMatch(entered: string, stored: string): boolean
```

- Create form has no status field.
- Edit form sends `expected_version` and has no status field.
- Delete form requires reason, optional note, and generates an idempotency key when opened.
- Recycle-bin devices never expose edit or status actions.

- [ ] **Step 1: Write failing pure Bun tests**

```typescript
test("allows only the confirmed status targets", () => {
  expect(allowedStatusTargets("scrapped")).toEqual([])
  expect(allowedStatusTargets("retired")).toEqual([
    "out_of_service",
    "scrapped",
  ])
})

test("device-code comparison is case-sensitive", () => {
  expect(isCaseSensitiveCodeMatch("EQ-01", "EQ-01")).toBe(true)
  expect(isCaseSensitiveCodeMatch("eq-01", "EQ-01")).toBe(false)
})
```

- [ ] **Step 2: Run Bun tests to verify they fail**

```text
cd frontend
bun test tests-bun/deviceLifecycle.test.ts
```

Expected: module not found.

- [ ] **Step 3: Generate Client and implement UI**

1. Run `bash scripts/generate-client.sh` only after backend OpenAPI is stable.
2. Implement the pure helpers.
3. Add create/edit/delete dialogs.
4. Add superuser-only action menu to the Devices table.
5. Invalidate `["devices"]` and `["device-recycle-bin"]` query keys after mutations.
6. Display API conflict messages without converting codes in the browser.

- [ ] **Step 4: Run frontend checks**

```text
cd frontend
bun test tests-bun
bunx tsc -p tsconfig.build.json
bun run lint
```

Expected: all pass.

- [ ] **Step 5: Commit**

```text
git add frontend/src/client frontend/src/components/Devices frontend/src/routes/_layout/devices.tsx frontend/tests-bun/deviceLifecycle.test.ts
git commit -m "feat: add device lifecycle write UI"
```

### Task 11: Add Recycle-Bin, Status, And Batch UI

**Files:**

- Create: `frontend/src/components/Devices/DeviceStatusDialog.tsx`
- Create: `frontend/src/components/Devices/DeviceRecycleBinTable.tsx`
- Create: `frontend/src/routes/_layout/devices.recycle-bin.tsx`
- Modify: `frontend/src/routes/_layout/devices.tsx`
- Modify: `frontend/src/components/Devices/columns.tsx`
- Modify: `frontend/src/components/Devices/DeviceActionsMenu.tsx`
- Modify: `frontend/src/components/Sidebar/AppSidebar.tsx`
- Modify generated `frontend/src/routeTree.gen.ts`
- Test: `frontend/tests-bun/deviceLifecycle.test.ts`

**Interfaces:**

- Status dialog renders only `allowedStatusTargets(currentStatus)`.
- Delete action is labelled “Move to recycle bin” and explains 10-year retention.
- Recycle-bin page is available only when `currentUser.is_superuser === true`.
- Batch selection stores device IDs in component state; it does not require TanStack row-selection internals.
- Each batch request creates one idempotency key per device.

- [ ] **Step 1: Write failing UI-model tests**

```typescript
test("maintenance allows returning to idle", () => {
  expect(allowedStatusTargets("maintenance")).toContain("idle")
})

test("scrapped has no transition actions", () => {
  expect(allowedStatusTargets("scrapped")).toHaveLength(0)
})
```

- [ ] **Step 2: Run tests to verify the new expectations fail where behavior is absent**

```text
cd frontend
bun test tests-bun/deviceLifecycle.test.ts
```

- [ ] **Step 3: Implement UI**

1. Add status dialog with reason and irreversible scrap warning.
2. Add recycle-bin route and table showing code, name, deleted time, reason, and expiry.
3. Add restore, retention-adjust, and reason-correction actions.
4. Add current-page multi-select checkboxes and batch delete/restore toolbars.
5. Show each batch item result and retain failed rows.
6. Add recycle-bin navigation only for superusers.

- [ ] **Step 4: Run frontend checks**

```text
cd frontend
bun test tests-bun
bunx tsc -p tsconfig.build.json
bun run lint
bunx vite build
```

Expected: PASS.

- [ ] **Step 5: Commit**

```text
git add frontend/src/components/Devices frontend/src/routes/_layout/devices.tsx frontend/src/routes/_layout/devices.recycle-bin.tsx frontend/src/components/Sidebar/AppSidebar.tsx frontend/src/routeTree.gen.ts frontend/tests-bun/deviceLifecycle.test.ts
git commit -m "feat: add device recycle bin and transition UI"
```

### Task 12: Real-Environment Acceptance

**Files:**

- Create: `frontend/tests/devices.lifecycle.real.spec.ts`
- Modify: `项目报告/2026-12/DEVICE_LIFECYCLE_CORE_ACCEPTANCE_2026-12-07.md`

**Interfaces:**

- Consumes the completed backend and frontend.
- Produces current evidence for all in-scope trace-matrix tests.

- [ ] **Step 1: Write Playwright acceptance cases**

At minimum:

- create mixed-case device and verify exact display;
- attempt `EQ`/`eq` coexistence;
- move device to recycle bin with reason;
- verify normal users cannot access recycle bin;
- restore device and verify original status;
- transition through allowed states;
- reject `scrapped` from non-retired state;
- batch delete with one stale-version failure and one success.

- [ ] **Step 2: Run the full backend suite against port 55433**

```text
docker compose --env-file backend/.env.test -f compose.test.yml up -d --wait db-test
cd backend
python scripts/run_isolated_tests.py device-lifecycle-core
```

Expected: all tests pass; coverage report shows the new lifecycle modules.

- [ ] **Step 3: Run frontend and real-browser tests**

```text
cd frontend
bun test tests-bun
bunx tsc -p tsconfig.build.json
bun run lint
bunx vite build
bunx playwright test tests/devices.lifecycle.real.spec.ts --project=chromium --reporter=line
```

Expected: all commands pass with a live isolated backend, database, frontend, and system Chrome.

- [ ] **Step 4: Write the acceptance report**

Record:

- commit hash;
- migration heads;
- database identity;
- test counts;
- browser/environment versions;
- each passed BR test ID;
- deferred BR-001 R15-R20 work;
- explicit statement that hard delete is not implemented or accepted.

- [ ] **Step 5: Stop and report**

Stop the isolated services and report results to the user. Do not claim user acceptance automatically.

```text
docker compose --env-file backend/.env.test -f compose.test.yml down
git add frontend/tests/devices.lifecycle.real.spec.ts 项目报告/2026-12/DEVICE_LIFECYCLE_CORE_ACCEPTANCE_2026-12-07.md
git commit -m "test: verify device lifecycle core"
```

## Trace Coverage Map

| Requirement range | Plan tasks |
|---|---|
| BR-001 R01-R14 | Tasks 3, 6, 7, 9, 10, 11, 12 |
| BR-001 R15-R20 | Deferred hard-delete plan; not implemented by this plan |
| BR-002 R01-R10 | Tasks 2, 5, 10, 12 |
| BR-003 R01-R06 | Global gate and all tasks |
| BR-004 R01-R05 | Deferred approval design; no device implementation |
| BR-005 R01-R11 | Tasks 4, 5, 8, 10, 11, 12 |
| BR-005 R12 | Deferred controlled import design |

## Self-Review

- Spec coverage: all unblocked BR-001/BR-002/BR-003/BR-005 rules map to tasks or an explicit deferred dependency.
- Step granularity: every task has a failing-test gate, implementation action, verification command, and commit.
- Type consistency: `DeviceDeletionReason`, `DeviceStatusEvent`, `expected_version`, `idempotency_key`, and command signatures are reused consistently.
- Review focus: each high-risk behavior has an owning automated test in Tasks 2, 6, 8, 9, 11, or 12.
- Proportion: the plan references the 53-rule trace matrix rather than repeating full business prose.

