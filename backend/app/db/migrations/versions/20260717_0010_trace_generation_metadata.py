"""Add generation metadata to request traces.

Revision ID: 20260717_0010
Revises: 20260717_0009
Create Date: 2026-07-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20260717_0010"
down_revision: str | None = "20260717_0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("request_traces", sa.Column("generation_latency_ms", sa.Float()))
    op.add_column("request_traces", sa.Column("first_token_latency_ms", sa.Float()))
    op.add_column(
        "request_traces",
        sa.Column(
            "prompt",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )
    op.alter_column("request_traces", "prompt", server_default=None)


def downgrade() -> None:
    op.drop_column("request_traces", "prompt")
    op.drop_column("request_traces", "first_token_latency_ms")
    op.drop_column("request_traces", "generation_latency_ms")
