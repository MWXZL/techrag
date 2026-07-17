"""Add document ingestion duration.

Revision ID: 20260717_0009
Revises: 20260717_0008
Create Date: 2026-07-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260717_0009"
down_revision: str | None = "20260717_0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column("ingestion_duration_ms", sa.Float(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("documents", "ingestion_duration_ms")
