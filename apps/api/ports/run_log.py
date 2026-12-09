"""RunLog port: one row per run, without any question or answer text."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

RunStatus = Literal[
    "completed",
    "cancelled",
    "budget_exceeded",
    "upstream_error",
    "internal_error",
    "quota_exceeded",
    "input_blocked",
    "running",
]
RunLabel = Literal["chat", "title"]


@dataclass(frozen=True)
class RunRecord:
    run_id: str
    subject_id: str
    status: RunStatus
    latency_ms: int
    tokens_in: int
    tokens_out: int
    created_at: datetime
    # Of the plan, only these two are kept: never its queries.
    intent: str | None = None
    tool_calls: int = 0
    # "chat" for an answer; "title" for the call that names a conversation.
    label: RunLabel = "chat"


class RunLog(Protocol):
    async def record(self, run: RunRecord) -> None: ...

    async def get(self, run_id: str) -> RunRecord | None: ...
