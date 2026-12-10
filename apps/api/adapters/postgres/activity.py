"""Run log and feedback in Postgres."""

from typing import get_args

from pydantic import TypeAdapter
from sqlalchemy.dialects.postgresql import insert

from adapters.postgres.engine import Sessions
from adapters.postgres.models import FeedbackRow, RunRow
from adapters.postgres.values import literal
from ports.feedback_repository import Feedback, Rating
from ports.run_log import RunLabel, RunRecord, RunStatus, RunTimings
from ports.usage_meter import LlmCall

_CALLS = TypeAdapter(tuple[LlmCall, ...])
_TIMINGS = TypeAdapter(RunTimings)


class PostgresRunLog:
    def __init__(self, sessions: Sessions) -> None:
        self._sessions = sessions

    async def record(self, run: RunRecord) -> None:
        row = RunRow(
            run_id=run.run_id,
            subject_id=run.subject_id,
            status=run.status,
            latency_ms=run.latency_ms,
            tokens_in=run.tokens_in,
            tokens_out=run.tokens_out,
            intent=run.intent,
            tool_calls=run.tool_calls,
            created_at=run.created_at,
            label=run.label,
            cache_hit_tokens=run.cache_hit_tokens,
            cache_miss_tokens=run.cache_miss_tokens,
            llm_calls=_CALLS.dump_python(run.llm_calls, mode="json"),
            timings=_TIMINGS.dump_python(run.timings, mode="json") if run.timings else None,
        )
        async with self._sessions.begin() as session:
            await session.merge(row)

    async def get(self, run_id: str) -> RunRecord | None:
        async with self._sessions() as session:
            row = await session.get(RunRow, run_id)
        if row is None:
            return None
        return RunRecord(
            run_id=row.run_id,
            subject_id=row.subject_id,
            status=literal(row.status, get_args(RunStatus)),
            latency_ms=row.latency_ms,
            tokens_in=row.tokens_in,
            tokens_out=row.tokens_out,
            created_at=row.created_at,
            intent=row.intent,
            tool_calls=row.tool_calls,
            label=literal(row.label, get_args(RunLabel)),
            cache_hit_tokens=row.cache_hit_tokens,
            cache_miss_tokens=row.cache_miss_tokens,
            llm_calls=_CALLS.validate_python(row.llm_calls),
            timings=_TIMINGS.validate_python(row.timings) if row.timings is not None else None,
        )


class PostgresFeedbackRepository:
    def __init__(self, sessions: Sessions) -> None:
        self._sessions = sessions

    async def save(self, feedback: Feedback) -> None:
        statement = insert(FeedbackRow).values(
            run_id=feedback.run_id,
            subject_id=feedback.subject_id,
            value=feedback.value,
            created_at=feedback.created_at,
            note=feedback.note,
        )
        async with self._sessions.begin() as session:
            await session.execute(
                statement.on_conflict_do_update(
                    index_elements=["run_id"],
                    set_={
                        "value": feedback.value,
                        "created_at": feedback.created_at,
                        "note": feedback.note,
                    },
                )
            )

    async def get(self, run_id: str) -> Feedback | None:
        async with self._sessions() as session:
            row = await session.get(FeedbackRow, run_id)
        if row is None:
            return None
        value: Rating = literal(row.value, get_args(Rating))
        return Feedback(row.run_id, row.subject_id, value, row.created_at, row.note)
