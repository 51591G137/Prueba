"""kitchen_only role flag and category menu_schedules table

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-16
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "menu_schedules",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("days", sa.Integer(), server_default=sa.text("127"), nullable=False),
        sa.Column("starts_at", sa.Time(), nullable=True),
        sa.Column("ends_at", sa.Time(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("days BETWEEN 1 AND 127", name=op.f("ck_menu_schedules_days_valid")),
        sa.CheckConstraint(
            "starts_at IS NULL OR ends_at IS NULL OR starts_at < ends_at",
            name=op.f("ck_menu_schedules_window_valid"),
        ),
        sa.ForeignKeyConstraint(["category_id"], ["categories.id"], name=op.f("fk_menu_schedules_category_id_categories")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_menu_schedules")),
    )
    op.create_index(op.f("ix_menu_schedules_category_id"), "menu_schedules", ["category_id"], unique=False)
    op.add_column("roles", sa.Column("kitchen_only", sa.Boolean(), server_default=sa.false(), nullable=False))

    roles = sa.table(
        "roles",
        sa.column("code", sa.String),
        sa.column("restaurant_id", sa.Integer),
        sa.column("kitchen_only", sa.Boolean),
    )
    op.execute(
        roles.update()
        .where(sa.and_(roles.c.code == "cook", roles.c.restaurant_id.is_(None)))
        .values(kitchen_only=True)
    )


def downgrade() -> None:
    if op.get_bind().dialect.name == "sqlite":
        # Native DROP COLUMN avoids recreating `roles`, which would cascade-delete privilege_role under PRAGMA foreign_keys=ON.
        op.execute(sa.text("ALTER TABLE roles DROP COLUMN kitchen_only"))
    else:
        op.drop_column("roles", "kitchen_only")
    op.drop_index(op.f("ix_menu_schedules_category_id"), table_name="menu_schedules")
    op.drop_table("menu_schedules")
