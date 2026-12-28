"""Add immutable device history

Revision ID: f1a2b3c4d5e6
Revises: e6b1c2d3f4a5
Create Date: 2026-12-25 00:00:00.000000

"""

from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op
from sqlmodel import Session, select

from app.device_history.commands import (
    HistoryActor,
    append_device_history_revision,
)
from app.device_history.models import DeviceHistoryOperationType
from app.models import Device

revision = "f1a2b3c4d5e6"
down_revision = "e6b1c2d3f4a5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "device_history_revision",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=False),
        sa.Column("revision_number", sa.Integer(), nullable=False),
        sa.Column("device_version_after", sa.Integer(), nullable=False),
        sa.Column("operation_type", sa.String(length=40), nullable=False),
        sa.Column("snapshot_schema_version", sa.Integer(), nullable=False),
        sa.Column("actor_type", sa.String(length=16), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("actor_display_name", sa.String(length=255), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.String(length=2000), nullable=True),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("snapshot_sha256", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "actor_type IN ('user', 'system')",
            name="ck_device_history_revision_actor_type",
        ),
        sa.CheckConstraint(
            "device_version_after > 0",
            name="ck_device_history_revision_device_version",
        ),
        sa.CheckConstraint(
            "revision_number > 0",
            name="ck_device_history_revision_number",
        ),
        sa.CheckConstraint(
            "operation_type IN ('migration_baseline', 'device_created', "
            "'device_updated', 'status_changed', 'device_soft_deleted', "
            "'device_restored', 'deletion_reason_corrected', "
            "'deletion_retention_adjusted')",
            name="ck_device_history_revision_operation",
        ),
        sa.CheckConstraint(
            "snapshot_schema_version > 0",
            name="ck_device_history_revision_schema",
        ),
        sa.CheckConstraint(
            "length(snapshot_sha256) = 64",
            name="ck_device_history_revision_sha256",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "device_id",
            "device_version_after",
            name="uq_device_history_revision_device_version",
        ),
        sa.UniqueConstraint(
            "device_id",
            "revision_number",
            name="uq_device_history_revision_number",
        ),
    )
    op.create_index(
        "ix_device_history_revision_device_operation",
        "device_history_revision",
        ["device_id", "operation_type"],
        unique=False,
    )
    op.create_index(
        "ix_device_history_revision_device_time",
        "device_history_revision",
        ["device_id", "occurred_at"],
        unique=False,
    )

    op.create_table(
        "device_history_change",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("revision_id", sa.Uuid(), nullable=False),
        sa.Column("field_path", sa.String(length=128), nullable=False),
        sa.Column("change_type", sa.String(length=16), nullable=False),
        sa.Column("before_value", sa.JSON(), nullable=True),
        sa.Column("after_value", sa.JSON(), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "change_type IN ('added', 'removed', 'changed')",
            name="ck_device_history_change_type",
        ),
        sa.CheckConstraint(
            "position > 0",
            name="ck_device_history_change_position",
        ),
        sa.ForeignKeyConstraint(
            ["revision_id"],
            ["device_history_revision.id"],
            name="fk_device_history_change_revision",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "revision_id",
            "field_path",
            name="uq_device_history_change_field",
        ),
    )
    op.create_index(
        "ix_device_history_change_field",
        "device_history_change",
        ["field_path"],
        unique=False,
    )
    op.create_index(
        "ix_device_history_change_revision",
        "device_history_change",
        ["revision_id"],
        unique=False,
    )

    op.create_table(
        "device_history_evidence_link",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("revision_id", sa.Uuid(), nullable=False),
        sa.Column("evidence_type", sa.String(length=32), nullable=False),
        sa.Column("evidence_id", sa.Uuid(), nullable=False),
        sa.Column("linked_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "evidence_type IN ('status_event', 'deletion_event')",
            name="ck_device_history_evidence_type",
        ),
        sa.ForeignKeyConstraint(
            ["revision_id"],
            ["device_history_revision.id"],
            name="fk_device_history_evidence_revision",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "revision_id",
            "evidence_type",
            "evidence_id",
            name="uq_device_history_evidence_link",
        ),
    )
    op.create_index(
        "ix_device_history_evidence_target",
        "device_history_evidence_link",
        ["evidence_type", "evidence_id"],
        unique=False,
    )

    session = Session(bind=op.get_bind())
    try:
        devices = session.exec(select(Device)).all()
        migration_time = datetime.now(UTC)
        actor = HistoryActor.system("System migration")
        for device in devices:
            append_device_history_revision(
                session=session,
                device=device,
                operation_type=DeviceHistoryOperationType.MIGRATION_BASELINE,
                actor=actor,
                occurred_at=migration_time,
                reason="Initial device history baseline",
            )
    finally:
        session.close()


def downgrade() -> None:
    op.drop_index(
        "ix_device_history_evidence_target",
        table_name="device_history_evidence_link",
    )
    op.drop_table("device_history_evidence_link")
    op.drop_index(
        "ix_device_history_change_revision",
        table_name="device_history_change",
    )
    op.drop_index(
        "ix_device_history_change_field",
        table_name="device_history_change",
    )
    op.drop_table("device_history_change")
    op.drop_index(
        "ix_device_history_revision_device_time",
        table_name="device_history_revision",
    )
    op.drop_index(
        "ix_device_history_revision_device_operation",
        table_name="device_history_revision",
    )
    op.drop_table("device_history_revision")
