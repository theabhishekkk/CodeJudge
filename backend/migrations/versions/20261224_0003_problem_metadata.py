"""Add difficulty and topic to problems.

Revision ID: 20261224_0003
Revises: 20261101_0002
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261224_0003"
down_revision = "20261101_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("problems", sa.Column("difficulty", sa.String(16), nullable=False, server_default="medium"))
    op.add_column("problems", sa.Column("topic", sa.String(64), nullable=False, server_default="General"))


def downgrade() -> None:
    op.drop_column("problems", "topic")
    op.drop_column("problems", "difficulty")
