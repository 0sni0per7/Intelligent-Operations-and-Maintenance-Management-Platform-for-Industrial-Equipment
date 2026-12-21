"""Make device codes case-sensitive

Revision ID: c9e8d7c6b5a4
Revises: b7d4e9f2a1c3
Create Date: 2026-12-07 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision = "c9e8d7c6b5a4"
down_revision = "b7d4e9f2a1c3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        "ck_device_code_normalized",
        "device",
        type_="check",
    )


def downgrade() -> None:
    connection = op.get_bind()
    mixed_case_count = connection.execute(
        sa.text(
            "SELECT count(*) FROM device "
            "WHERE device_code <> upper(btrim(device_code))"
        )
    ).scalar_one()
    if mixed_case_count:
        raise RuntimeError(
            "Cannot restore uppercase-only device codes while mixed-case "
            "device codes exist"
        )

    op.create_check_constraint(
        "ck_device_code_normalized",
        "device",
        "device_code = upper(btrim(device_code))",
    )
