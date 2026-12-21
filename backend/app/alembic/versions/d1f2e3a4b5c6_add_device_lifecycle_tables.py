"""Add device lifecycle tables

Revision ID: d1f2e3a4b5c6
Revises: c9e8d7c6b5a4
Create Date: 2026-12-07 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "d1f2e3a4b5c6"
down_revision = "c9e8d7c6b5a4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_STATUS_VALUES = (
    "'in_service', 'idle', 'maintenance', "
    "'out_of_service', 'retired', 'scrapped'"
)


def upgrade() -> None:
    op.add_column(
        "device",
        sa.Column(
            "version",
            sa.Integer(),
            server_default=sa.text("1"),
            nullable=False,
        ),
    )

    op.create_table(
        "device_deletion_cycle",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("device_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("cycle_number", sa.Integer(), nullable=False),
        sa.Column(
            "deleted_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column("deleted_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "deleted_by_snapshot",
            sa.String(length=255),
            nullable=False,
        ),
        sa.Column("reason_code", sa.String(length=32), nullable=False),
        sa.Column("reason_note", sa.String(length=2000), nullable=True),
        sa.Column(
            "retention_expires_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            "restored_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "version",
            sa.Integer(),
            server_default=sa.text("1"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "reason_code IN ("
            "'scrapped', 'eliminated', 'deactivated', "
            "'duplicate_entry', 'data_error', 'other'"
            ")",
            name="ck_device_deletion_cycle_reason",
        ),
        sa.CheckConstraint(
            "retention_expires_at > deleted_at",
            name="ck_device_deletion_cycle_retention",
        ),
        sa.CheckConstraint(
            "reason_code <> 'other' OR "
            "(reason_note IS NOT NULL AND btrim(reason_note) <> '')",
            name="ck_device_deletion_cycle_other_note",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_device_deletion_cycle"),
        sa.UniqueConstraint(
            "device_id",
            "cycle_number",
            name="uq_device_deletion_cycle_device_number",
        ),
    )
    op.create_index(
        "ix_device_deletion_cycle_device_id",
        "device_deletion_cycle",
        ["device_id"],
        unique=False,
    )
    op.create_index(
        "uq_device_deletion_cycle_active",
        "device_deletion_cycle",
        ["device_id"],
        unique=True,
        postgresql_where=sa.text("closed_at IS NULL"),
    )

    op.create_table(
        "device_deletion_event",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "deletion_cycle_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column("device_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("previous_reason_code", sa.String(length=32), nullable=True),
        sa.Column("new_reason_code", sa.String(length=32), nullable=True),
        sa.Column(
            "previous_retention_expires_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "new_retention_expires_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column("note", sa.String(length=2000), nullable=True),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_snapshot", sa.String(length=255), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.CheckConstraint(
            "event_type IN ("
            "'deleted', 'reason_corrected', "
            "'retention_adjusted', 'restored'"
            ")",
            name="ck_device_deletion_event_type",
        ),
        sa.ForeignKeyConstraint(
            ["deletion_cycle_id"],
            ["device_deletion_cycle.id"],
            name="fk_device_deletion_event_cycle",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_device_deletion_event"),
    )
    op.create_index(
        "ix_device_deletion_event_device_id",
        "device_deletion_event",
        ["device_id"],
        unique=False,
    )
    op.create_index(
        "ix_device_deletion_event_cycle_id",
        "device_deletion_event",
        ["deletion_cycle_id"],
        unique=False,
    )
    op.create_index(
        "uq_device_deletion_event_idempotency_key",
        "device_deletion_event",
        ["idempotency_key"],
        unique=True,
    )

    op.create_table(
        "device_status_event",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("device_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_status", sa.String(length=20), nullable=True),
        sa.Column("to_status", sa.String(length=20), nullable=False),
        sa.Column("reason", sa.String(length=1000), nullable=False),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_snapshot", sa.String(length=255), nullable=False),
        sa.Column("version_before", sa.Integer(), nullable=False),
        sa.Column("version_after", sa.Integer(), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.CheckConstraint(
            f"from_status IS NULL OR from_status IN ({_STATUS_VALUES})",
            name="ck_device_status_event_from_status",
        ),
        sa.CheckConstraint(
            f"to_status IN ({_STATUS_VALUES})",
            name="ck_device_status_event_to_status",
        ),
        sa.CheckConstraint(
            "version_after = version_before + 1",
            name="ck_device_status_event_version",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_device_status_event"),
    )
    op.create_index(
        "ix_device_status_event_device_id",
        "device_status_event",
        ["device_id"],
        unique=False,
    )
    op.create_index(
        "uq_device_status_event_idempotency_key",
        "device_status_event",
        ["idempotency_key"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(
        "uq_device_status_event_idempotency_key",
        table_name="device_status_event",
    )
    op.drop_index(
        "ix_device_status_event_device_id",
        table_name="device_status_event",
    )
    op.drop_table("device_status_event")

    op.drop_index(
        "uq_device_deletion_event_idempotency_key",
        table_name="device_deletion_event",
    )
    op.drop_index(
        "ix_device_deletion_event_cycle_id",
        table_name="device_deletion_event",
    )
    op.drop_index(
        "ix_device_deletion_event_device_id",
        table_name="device_deletion_event",
    )
    op.drop_table("device_deletion_event")

    op.drop_index(
        "uq_device_deletion_cycle_active",
        table_name="device_deletion_cycle",
    )
    op.drop_index(
        "ix_device_deletion_cycle_device_id",
        table_name="device_deletion_cycle",
    )
    op.drop_table("device_deletion_cycle")
    op.drop_column("device", "version")
