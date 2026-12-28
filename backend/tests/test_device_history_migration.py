import os
import subprocess
import sys
import uuid
from datetime import UTC, datetime, timedelta

import psycopg
from sqlalchemy.engine import make_url

from app.core.config import settings


def _psycopg_connection(database: str) -> psycopg.Connection[tuple[object, ...]]:
    url = make_url(str(settings.DATABASE_URL))
    return psycopg.connect(
        host=url.host,
        port=url.port or 5432,
        dbname=database,
        user=url.username,
        password=url.password,
    )


def _run_alembic(backend_dir: object, database_url: str, revision: str) -> None:
    env = os.environ.copy()
    env["DATABASE_URL"] = database_url
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", revision],
        cwd=str(backend_dir),
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )


def test_upgrade_builds_truthful_baseline_and_preserves_legacy_evidence() -> None:
    source_url = make_url(str(settings.DATABASE_URL))
    temporary_database = f"app_history_{uuid.uuid4().hex[:12]}"
    with _psycopg_connection("postgres") as admin_connection:
        admin_connection.autocommit = True
        admin_connection.execute(f'CREATE DATABASE "{temporary_database}"')

    temporary_url = source_url.set(database=temporary_database).render_as_string(
        hide_password=False
    )
    backend_dir = os.getcwd()
    try:
        _run_alembic(backend_dir, temporary_url, "e6b1c2d3f4a5")
        device_id = uuid.uuid4()
        actor_id = uuid.uuid4()
        deleted_at = datetime.now(UTC) - timedelta(hours=1)
        with _psycopg_connection(temporary_database) as connection:
            connection.execute(
                """
                INSERT INTO device (
                    id, device_code, name, status, version, created_at, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    device_id,
                    "Legacy-Mixed-Case",
                    "Legacy Device",
                    "maintenance",
                    4,
                    deleted_at,
                    deleted_at,
                ),
            )
            connection.execute(
                """
                INSERT INTO device_deletion_cycle (
                    id, device_id, cycle_number, deleted_at, deleted_by_id,
                    deleted_by_snapshot, reason_code, reason_note,
                    retention_expires_at, version
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    uuid.uuid4(),
                    device_id,
                    1,
                    deleted_at,
                    actor_id,
                    "Legacy operator",
                    "data_error",
                    "Legacy reason",
                    deleted_at + timedelta(days=10),
                    1,
                ),
            )
            connection.execute(
                """
                INSERT INTO device_status_event (
                    id, device_id, from_status, to_status, reason, actor_id,
                    actor_snapshot, version_before, version_after, occurred_at,
                    idempotency_key
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    uuid.uuid4(),
                    device_id,
                    "idle",
                    "maintenance",
                    "Legacy status",
                    actor_id,
                    "Legacy operator",
                    1,
                    2,
                    deleted_at,
                    f"legacy-migration-{uuid.uuid4()}",
                ),
            )
            connection.commit()

        _run_alembic(backend_dir, temporary_url, "head")
        with _psycopg_connection(temporary_database) as connection:
            revision_count = connection.execute(
                "SELECT count(*) FROM device_history_revision"
            ).fetchone()
            revision = connection.execute(
                "SELECT operation_type, device_version_after, snapshot "
                "FROM device_history_revision WHERE device_id = %s",
                (device_id,),
            ).fetchone()
            link_count = connection.execute(
                "SELECT count(*) FROM device_history_evidence_link"
            ).fetchone()
            legacy_status_count = connection.execute(
                "SELECT count(*) FROM device_status_event WHERE device_id = %s",
                (device_id,),
            ).fetchone()

        assert revision_count == (1,)
        assert revision is not None
        assert revision[0] == "migration_baseline"
        assert revision[1] == 4
        assert revision[2]["device_code"] == "Legacy-Mixed-Case"
        assert revision[2]["deletion_state"]["reason_code"] == "data_error"
        assert link_count == (0,)
        assert legacy_status_count == (1,)
    finally:
        with _psycopg_connection("postgres") as admin_connection:
            admin_connection.autocommit = True
            admin_connection.execute(
                f'DROP DATABASE IF EXISTS "{temporary_database}" WITH (FORCE)'
            )
