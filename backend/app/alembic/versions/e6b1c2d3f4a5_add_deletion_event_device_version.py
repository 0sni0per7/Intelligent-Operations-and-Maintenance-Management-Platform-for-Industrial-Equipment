"""Add deletion-event device version

Revision ID: e6b1c2d3f4a5
Revises: d1f2e3a4b5c6
Create Date: 2026-12-08 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision = "e6b1c2d3f4a5"
down_revision = "d1f2e3a4b5c6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Historical events did not persist their request version. Defaulting them
    # to version 1 makes any accidental replay of those old keys fail closed.
    op.add_column(
        "device_deletion_event",
        sa.Column(
            "device_version_before",
            sa.Integer(),
            server_default=sa.text("1"),
            nullable=False,
        ),
    )
    op.alter_column(
        "device_deletion_event",
        "device_version_before",
        server_default=None,
    )


def downgrade() -> None:
    op.drop_column("device_deletion_event", "device_version_before")
