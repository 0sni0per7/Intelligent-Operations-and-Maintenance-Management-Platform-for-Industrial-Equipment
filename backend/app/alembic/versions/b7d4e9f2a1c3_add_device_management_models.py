"""Add device management models

Revision ID: b7d4e9f2a1c3
Revises: fe56fa70289e
Create Date: 2026-11-12 00:00:00.000000

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "b7d4e9f2a1c3"
down_revision = "fe56fa70289e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "device_category",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "btrim(name) <> ''",
            name="ck_device_category_name_nonblank",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_device_category"),
    )
    op.create_index(
        "ix_device_category_name",
        "device_category",
        ["name"],
        unique=True,
    )

    op.create_table(
        "device",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("device_code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("model", sa.String(length=128), nullable=True),
        sa.Column("manufacturer", sa.String(length=255), nullable=True),
        sa.Column("location", sa.String(length=255), nullable=True),
        sa.Column("purchase_date", sa.Date(), nullable=True),
        sa.Column("commissioned_at", sa.Date(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default="idle",
            nullable=False,
        ),
        sa.Column("responsible_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("notes", sa.String(length=2000), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ("
            "'in_service', 'idle', 'maintenance', "
            "'out_of_service', 'retired', 'scrapped'"
            ")",
            name="ck_device_status",
        ),
        sa.CheckConstraint(
            "btrim(device_code) <> ''",
            name="ck_device_code_nonblank",
        ),
        sa.CheckConstraint(
            "device_code = upper(btrim(device_code))",
            name="ck_device_code_normalized",
        ),
        sa.CheckConstraint(
            "btrim(name) <> ''",
            name="ck_device_name_nonblank",
        ),
        sa.ForeignKeyConstraint(
            ["responsible_user_id"],
            ["user.id"],
            name="fk_device_responsible_user_id_user",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_device"),
    )
    op.create_index(
        "ix_device_device_code",
        "device",
        ["device_code"],
        unique=True,
    )
    op.create_index(
        "ix_device_responsible_user_id",
        "device",
        ["responsible_user_id"],
        unique=False,
    )
    op.create_index(
        "ix_device_status",
        "device",
        ["status"],
        unique=False,
    )

    op.create_table(
        "device_category_link",
        sa.Column("device_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["device_id"],
            ["device.id"],
            name="fk_dcl_device_id_device",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["device_category.id"],
            name="fk_dcl_category_id_category",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "device_id",
            "category_id",
            name="pk_device_category_link",
        ),
    )
    op.create_index(
        "ix_device_category_link_category_id",
        "device_category_link",
        ["category_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_device_category_link_category_id",
        table_name="device_category_link",
    )
    op.drop_table("device_category_link")

    op.drop_index("ix_device_status", table_name="device")
    op.drop_index("ix_device_responsible_user_id", table_name="device")
    op.drop_index("ix_device_device_code", table_name="device")
    op.drop_table("device")

    op.drop_index("ix_device_category_name", table_name="device_category")
    op.drop_table("device_category")
