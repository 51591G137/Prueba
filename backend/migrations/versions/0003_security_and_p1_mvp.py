"""security and p1 mvp columns (token_version, tax_rate, reservation duration/guests)

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-16
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(
            sa.Column("token_version", sa.Integer(), server_default=sa.text("0"), nullable=False)
        )

    with op.batch_alter_table("items") as batch_op:
        batch_op.add_column(
            sa.Column(
                "tax_rate",
                sa.Numeric(precision=5, scale=2, asdecimal=True),
                server_default=sa.text("10.00"),
                nullable=False,
            )
        )

    with op.batch_alter_table("orders_item") as batch_op:
        batch_op.add_column(
            sa.Column(
                "tax_rate",
                sa.Numeric(precision=5, scale=2, asdecimal=True),
                server_default=sa.text("10.00"),
                nullable=False,
            )
        )

    with op.batch_alter_table("bill_items") as batch_op:
        batch_op.add_column(
            sa.Column(
                "tax_rate",
                sa.Numeric(precision=5, scale=2, asdecimal=True),
                server_default=sa.text("10.00"),
                nullable=False,
            )
        )

    with op.batch_alter_table("reservations") as batch_op:
        batch_op.add_column(
            sa.Column("duration_minutes", sa.Integer(), server_default=sa.text("90"), nullable=False)
        )
        batch_op.add_column(sa.Column("guests", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("reservations") as batch_op:
        batch_op.drop_column("guests")
        batch_op.drop_column("duration_minutes")

    with op.batch_alter_table("bill_items") as batch_op:
        batch_op.drop_column("tax_rate")

    with op.batch_alter_table("orders_item") as batch_op:
        batch_op.drop_column("tax_rate")

    with op.batch_alter_table("items") as batch_op:
        batch_op.drop_column("tax_rate")

    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_column("token_version")
