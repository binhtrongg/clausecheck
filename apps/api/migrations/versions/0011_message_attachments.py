"""what a message sent with it: a snapshot per message, and size and kind per document

Revision ID: 0011
Revises: 0010
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Nullable: documents made before this have neither, and say so rather than guess.
    op.add_column("documents", sa.Column("kind", sa.String(), nullable=True))
    op.add_column("documents", sa.Column("size_bytes", sa.BigInteger(), nullable=True))
    # A copy, because the document row is deleted when it expires and the message outlives it.
    op.add_column(
        "messages",
        sa.Column(
            "attachments",
            postgresql.JSONB(),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("messages", "attachments")
    op.drop_column("documents", "size_bytes")
    op.drop_column("documents", "kind")
