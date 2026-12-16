"""The search-only gate: the agentic search alone, for the arms A and C, before any answer is
generated. It stops the measurement when plan_once finds clearly less of what the question needs.

Coverage is the share of a question's required (core) articles that the search returned.
"""

from pydantic import BaseModel

from agent.context import SearchContext, attachment_meta
from app.composition import Container
from eval.runners.dataset import DevQuestion
from eval.runners.shipping_run import _context_of
from eval.runners.tracing import Traced
from events.emitter import RunEmitter
from events.schema import Event

# Coverage may fall this far below A before the measurement stops.
MAX_COVERAGE_DROP = 0.05


class _Discard:
    """Search events are not kept: the gate needs the articles, not the stream."""

    async def emit(self, event: Event) -> None:
        return None


class GateRecord(BaseModel):
    id: str
    core: list[int]
    found: list[int]
    coverage: float | None
    planner_calls: int
    stop_reason: str


def coverage(core: list[int], found: list[int]) -> float | None:
    if not core:
        return None
    return len(set(core) & set(found)) / len(set(core))


def mean_coverage(records: list[GateRecord]) -> float | None:
    values = [r.coverage for r in records if r.coverage is not None]
    return sum(values) / len(values) if values else None


def gate_stops(coverage_a: float | None, coverage_c: float | None) -> bool:
    if coverage_a is None or coverage_c is None:
        return True
    return coverage_c < coverage_a - MAX_COVERAGE_DROP


async def search_only(container: Container, run_with: Traced, question: DevQuestion) -> GateRecord:
    agent = run_with.pipeline.agent
    if agent is None:
        raise SystemExit("the gate needs agentic search on")
    context = _context_of(question)
    search_context = SearchContext(
        history=(),
        attachments=attachment_meta(context.attachments) if context else (),
        flags=(),
    )
    emitter = RunEmitter(_Discard(), container.clock, run_id=question.id)
    outcome = await agent.search(question.question, emitter, search_context)
    found = sorted({a.article_no for a in outcome.articles})
    return GateRecord(
        id=question.id,
        core=question.core,
        found=found,
        coverage=coverage(question.core, found),
        planner_calls=outcome.planner_calls,
        stop_reason=outcome.stop_reason,
    )
