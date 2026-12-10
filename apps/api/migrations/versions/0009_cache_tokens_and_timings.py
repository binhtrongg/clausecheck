"""prompt cache tokens in both ledgers, and per-call counts and stage timings of a run

Revision ID: 0009
Revises: 0008
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TOKEN_COLUMNS = ("cache_hit_tokens", "cache_miss_tokens")
TABLES = ("runs", "daily_cost")


def upgrade() -> None:
    for table in TABLES:
        for name in TOKEN_COLUMNS:
            op.add_column(table, sa.Column(name, sa.Integer(), server_default="0", nullable=False))
    op.add_column(
        "runs",
        sa.Column(
            "llm_calls", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
    )
    op.add_column("runs", sa.Column("timings", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("runs", "timings")
    op.drop_column("runs", "llm_calls")
    for table in TABLES:
        for name in TOKEN_COLUMNS:
            op.drop_column(table, name)
