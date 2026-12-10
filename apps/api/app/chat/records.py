"""The run log rows of a chat run: one when it starts, one that replaces it when it ends."""

from app.chat.state import Run
from ports.run_log import RunRecord, RunTimings


def started_record(run: Run) -> RunRecord:
    return RunRecord(
        run_id=run.opened.run_id,
        subject_id=run.opened.caller.subject.id,
        status="running",
        latency_ms=0,
        tokens_in=0,
        tokens_out=0,
        created_at=run.started_at,
    )


def finished_record(run: Run, latency_ms: int, timings: RunTimings) -> RunRecord:
    search = run.answer.search if run.answer else None
    return RunRecord(
        run_id=run.opened.run_id,
        subject_id=run.opened.caller.subject.id,
        status=run.status,
        latency_ms=latency_ms,
        tokens_in=run.usage.input_tokens,
        tokens_out=run.usage.output_tokens,
        created_at=run.started_at,
        tool_calls=len(search.tool_calls) if search else 0,
        intent=search.intent if search else None,
        cache_hit_tokens=run.usage.cache_hit_tokens,
        cache_miss_tokens=run.usage.cache_miss_tokens,
        llm_calls=tuple(run.usage.llm_calls),
        timings=timings,
    )
