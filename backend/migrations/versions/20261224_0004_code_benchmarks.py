"""Add function-style benchmark problems and submission attempts.

Revision ID: 20261224_0004
Revises: 20261224_0003
Create Date: 2026-12-24
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261224_0004"
down_revision = "20261224_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("problems", sa.Column("dataset", sa.String(length=32), nullable=True))
    op.add_column("problems", sa.Column("external_id", sa.String(length=64), nullable=True))
    op.add_column("problems", sa.Column("entry_point", sa.String(length=255), nullable=True))
    op.create_unique_constraint(
        "uq_problem_dataset_external_id", "problems", ["dataset", "external_id"]
    )
    op.add_column(
        "submissions", sa.Column("attempts", sa.Integer(), nullable=False, server_default="0")
    )


def downgrade() -> None:
    op.drop_column("submissions", "attempts")
    op.drop_constraint("uq_problem_dataset_external_id", "problems", type_="unique")
    op.drop_column("problems", "entry_point")
    op.drop_column("problems", "external_id")
    op.drop_column("problems", "dataset")
