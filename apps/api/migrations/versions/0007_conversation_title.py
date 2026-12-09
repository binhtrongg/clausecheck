"""conversation title, its lock, and the label of a run

Revision ID: 0007
Revises: 0006
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "conversations", sa.Column("title", sa.String(), server_default="", nullable=False)
    )
    op.add_column(
        "conversations",
        sa.Column("title_locked", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column("runs", sa.Column("label", sa.String(), server_default="chat", nullable=False))


def downgrade() -> None:
    op.drop_column("runs", "label")
    op.drop_column("conversations", "title_locked")
    op.drop_column("conversations", "title")
