"""RunLog port: one row per run, without any question or answer text."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

from ports.usage_meter import LlmCall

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
class PlanRound:
    """One planning round: the model call, then the tools it asked for."""

    llm_ms: int
    act_ms: int = 0


@dataclass(frozen=True)
class RunTimings:
    """Durations of one run's stages, counted from when the question was taken in."""

    total_ms: int
    # None for the stages a run did not reach or does not have.
    before_planner_ms: int | None = None
    rounds: tuple[PlanRound, ...] = ()
    answer_to_first_text_ms: int | None = None
    first_text_ms: int | None = None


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
    # Prompt tokens of the language model calls by cache outcome, and each call on its own.
    cache_hit_tokens: int = 0
    cache_miss_tokens: int = 0
    llm_calls: tuple[LlmCall, ...] = ()
    timings: RunTimings | None = None


class RunLog(Protocol):
    async def record(self, run: RunRecord) -> None: ...

    async def get(self, run_id: str) -> RunRecord | None: ...
