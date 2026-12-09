"""document file name and read progress

Revision ID: 0006
Revises: 0005
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "documents", sa.Column("pages_done", sa.Integer(), server_default="0", nullable=False)
    )
    op.add_column(
        "documents", sa.Column("filename", sa.String(), server_default="", nullable=False)
    )


def downgrade() -> None:
    op.drop_column("documents", "filename")
    op.drop_column("documents", "pages_done")
