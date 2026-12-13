"""Tables of DESIGN section 6.3. Migrations are generated from and checked against these."""

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    String,
    Text,
    false,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True), str: String}


class UserRow(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(primary_key=True)
    google_sub: Mapped[str] = mapped_column(unique=True)
    created_at: Mapped[datetime]


class ConsentRow(Base):
    __tablename__ = "consents"
    subject_id: Mapped[str] = mapped_column(primary_key=True)
    notice_version: Mapped[str] = mapped_column(primary_key=True)
    subject_kind: Mapped[str]
    accepted_at: Mapped[datetime]


class QuotaRow(Base):
    __tablename__ = "quota_usage"
    subject_id: Mapped[str] = mapped_column(primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    questions: Mapped[int] = mapped_column(default=0)
    uploads: Mapped[int] = mapped_column(default=0)


class DailyCostRow(Base):
    __tablename__ = "daily_cost"
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    usd: Mapped[float] = mapped_column(default=0.0)
    neurons: Mapped[float] = mapped_column(default=0.0)
    cache_hit_tokens: Mapped[int] = mapped_column(server_default="0")
    cache_miss_tokens: Mapped[int] = mapped_column(server_default="0")


class RunRow(Base):
    __tablename__ = "runs"
    run_id: Mapped[str] = mapped_column(primary_key=True)
    subject_id: Mapped[str] = mapped_column(index=True)
    status: Mapped[str]
    latency_ms: Mapped[int]
    tokens_in: Mapped[int]
    tokens_out: Mapped[int]
    intent: Mapped[str | None]
    tool_calls: Mapped[int]
    created_at: Mapped[datetime]
    # What the call was for: "chat" for an answer, "title" for naming a conversation.
    label: Mapped[str] = mapped_column(server_default="chat")
    cache_hit_tokens: Mapped[int] = mapped_column(server_default="0")
    cache_miss_tokens: Mapped[int] = mapped_column(server_default="0")
    # Counts and durations only, never text.
    llm_calls: Mapped[list[dict[str, int]]] = mapped_column(JSONB, server_default=text("'[]'"))
    timings: Mapped[dict[str, object] | None] = mapped_column(JSONB)


class FeedbackRow(Base):
    __tablename__ = "feedback"
    run_id: Mapped[str] = mapped_column(primary_key=True)
    subject_id: Mapped[str]
    value: Mapped[str]
    created_at: Mapped[datetime]
    note: Mapped[str | None]


class DocumentRow(Base):
    __tablename__ = "documents"
    doc_id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(index=True)
    status: Mapped[str]
    error_code: Mapped[str | None]
    pages: Mapped[int | None]
    pages_done: Mapped[int] = mapped_column(server_default="0")
    tokens: Mapped[int | None]
    sha256: Mapped[str]
    created_at: Mapped[datetime]
    expires_at: Mapped[datetime] = mapped_column(index=True)
    filename: Mapped[str] = mapped_column(server_default="")
    kind: Mapped[str | None]
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)


class ConversationRow(Base):
    __tablename__ = "conversations"
    __table_args__ = (Index("ix_conversations_subject_updated", "subject_id", "updated_at"),)
    id: Mapped[str] = mapped_column(primary_key=True)
    subject_id: Mapped[str]
    active_run_id: Mapped[str | None]
    locked_until: Mapped[datetime | None]
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]
    expires_at: Mapped[datetime] = mapped_column(index=True)
    preview: Mapped[str] = mapped_column(server_default="")
    title: Mapped[str] = mapped_column(server_default="")
    title_locked: Mapped[bool] = mapped_column(server_default=false())


class MessageRow(Base):
    __tablename__ = "messages"
    id: Mapped[str] = mapped_column(primary_key=True)
    # Keeps insertion order when two messages share a timestamp.
    position: Mapped[int] = mapped_column(BigInteger, Identity())
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    run_id: Mapped[str]
    role: Mapped[str]
    content: Mapped[str] = mapped_column(Text)
    status: Mapped[str]
    citations: Mapped[list[dict[str, str | int | None]]] = mapped_column(JSONB)
    article_ids: Mapped[list[int]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    attachments: Mapped[list[dict[str, str | int | None]]] = mapped_column(
        JSONB, server_default=text("'[]'::jsonb")
    )
    created_at: Mapped[datetime]
