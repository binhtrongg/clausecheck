"""Run a plan: queries in parallel, then the old search loop only if nothing was found.

The code, not the model, decides what may run: tools by intent, known law ids, a cap on queries.
An article number from the plan is only a hint: `get_article` reads the real text first.
"""

import asyncio
import json
import logging
from collections.abc import Mapping
from dataclasses import dataclass, replace

from agent.agentic import PLAN_LABEL, AgenticSearch, SearchOutcome, ToolRecord, merge_articles
from agent.context import SearchContext
from agent.plan import Intent, PlannedCalc, PlannedQuery, SearchPlan
from agent.planner import Planner
from agent.tools import Tool, ToolContext, ToolName, ToolRequest, ToolResult, step_kind
from events.emitter import RunEmitter
from events.schema import StatusDelta, StepBlock
from ports.errors import BudgetExceededError, PortError
from retrieval.search import Retriever

logger = logging.getLogger(__name__)

SEARCH_TOOLS: frozenset[ToolName] = frozenset({"search_law", "get_article"})
CALC_TOOLS: frozenset[ToolName] = frozenset({"calc_severance", "calc_overtime", "calc_leave"})
# Tools a plan may use for each intent. Answering without searching is allowed only for the
# last two.
ALLOWED_TOOLS: Mapping[Intent, frozenset[ToolName]] = {
    "legal_qa": SEARCH_TOOLS,
    "calc": SEARCH_TOOLS | CALC_TOOLS,
    "check_contract": SEARCH_TOOLS,
    "out_of_scope": frozenset(),
    "chitchat": frozenset(),
}


@dataclass(frozen=True)
class _Job:
    name: ToolName
    arguments: str


@dataclass(frozen=True)
class _Done:
    request: ToolRequest
    result: ToolResult


def _query_job(query: PlannedQuery) -> _Job:
    if query.tool == "search_law":
        return _Job("search_law", f'{{"query": {_json(query.q or "")}}}')
    return _Job("get_article", f'{{"article_no": {query.article}, "follow_refs": false}}')


def _json(text: str) -> str:
    return json.dumps(text, ensure_ascii=False)


class PlannedSearch:
    """Same `search` as AgenticSearch, so that the answer pipeline takes either."""

    def __init__(
        self,
        planner: Planner,
        tools: Mapping[str, Tool],
        fallback: Retriever,
        *,
        law_ids: frozenset[str],
        max_queries: int,
        fallback_top_k: int,
        supplement: AgenticSearch | None,
    ) -> None:
        self._planner = planner
        self._tools = tools
        self._fallback = fallback
        self._law_ids = law_ids
        self._max_queries = max_queries
        self._fallback_top_k = fallback_top_k
        self._supplement = supplement

    async def search(
        self, question: str, emitter: RunEmitter, context: SearchContext | None = None
    ) -> SearchOutcome:
        context = context or SearchContext((), (), ())
        async with emitter.block(StepBlock(kind="plan", label=PLAN_LABEL)) as block_id:
            result = await self._planner.plan(question, context)
            await emitter.delta(block_id, StatusDelta(text=_plan_status(result.plan)))
        if result.plan is None:
            return await self._fallback_search(
                question, emitter, result.input_tokens, result.output_tokens
            )
        jobs = self._jobs(result.plan)
        done = await self._run_all(jobs, emitter)
        outcome = SearchOutcome(
            articles=tuple(merge_articles([d.result.articles for d in done])),
            tool_calls=tuple(
                ToolRecord(
                    d.request.name,
                    d.request.argument,
                    tuple(a.article_no for a in d.result.articles),
                )
                for d in done
            ),
            planner_calls=1,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            stop_reason="enough",
            calculations=tuple(d.result.calculation for d in done if d.result.calculation),
            intent=result.plan.intent,
        )
        if outcome.articles or not jobs or self._supplement is None:
            return outcome
        return await self._supplemented(self._supplement, outcome, question, emitter, context)

    def _jobs(self, plan: SearchPlan) -> list[_Job]:
        allowed = ALLOWED_TOOLS[plan.intent]
        jobs: list[_Job] = []
        for query in plan.queries:
            if query.tool not in allowed or query.law_id not in self._law_ids:
                logger.info("plan query dropped: tool %s or law id not allowed", query.tool)
                continue
            jobs.append(_query_job(query))
        if len(jobs) > self._max_queries:
            logger.info("plan queries dropped: %d over the cap", len(jobs) - self._max_queries)
            jobs = jobs[: self._max_queries]
        if plan.calc is not None:
            jobs.extend(self._calc_job(plan.calc, allowed))
        return jobs

    @staticmethod
    def _calc_job(calc: PlannedCalc, allowed: frozenset[ToolName]) -> list[_Job]:
        if calc.tool not in allowed:
            logger.info("plan calculation dropped: not allowed for this intent")
            return []
        return [_Job(calc.tool, calc.arguments)]

    async def _run_all(self, jobs: list[_Job], emitter: RunEmitter) -> list[_Done]:
        results = await asyncio.gather(*(self._run(job, emitter) for job in jobs))
        return [done for done in results if done is not None]

    async def _run(self, job: _Job, emitter: RunEmitter) -> _Done | None:
        tool = self._tools.get(job.name)
        request = tool.parse(job.arguments) if tool else None
        if tool is None or request is None:
            logger.warning("plan step %r has arguments that do not fit", job.name)
            return None
        step = StepBlock(kind=step_kind(request.name), label=request.label)
        try:
            async with emitter.block(step) as block_id:
                result = await tool.run(request, ToolContext())
                found = (
                    "đã tính xong"
                    if result.calculation
                    else f"tìm được {len(result.articles)} điều"
                )
                await emitter.delta(block_id, StatusDelta(text=found))
        except BudgetExceededError:
            raise
        except PortError as exc:
            logger.error("plan step %r failed: %s", job.name, type(exc).__name__)
            return None
        return _Done(request, result)

    @staticmethod
    async def _supplemented(
        supplement: AgenticSearch,
        first: SearchOutcome,
        question: str,
        emitter: RunEmitter,
        context: SearchContext,
    ) -> SearchOutcome:
        more = await supplement.search(question, emitter, context)
        return replace(
            more,
            tool_calls=first.tool_calls + more.tool_calls,
            planner_calls=first.planner_calls + more.planner_calls,
            input_tokens=first.input_tokens + more.input_tokens,
            output_tokens=first.output_tokens + more.output_tokens,
            intent=first.intent,
        )

    async def _fallback_search(
        self, question: str, emitter: RunEmitter, tokens_in: int, tokens_out: int
    ) -> SearchOutcome:
        """The plan did not parse: dense search with the user's own words."""
        step = StepBlock(kind="search_law", label="Đang tìm điều luật liên quan")
        async with emitter.block(step) as block_id:
            articles = await self._fallback.search(question, self._fallback_top_k)
            await emitter.delta(block_id, StatusDelta(text=f"tìm được {len(articles)} điều"))
        return SearchOutcome(
            articles=tuple(articles),
            tool_calls=(),
            planner_calls=1,
            input_tokens=tokens_in,
            output_tokens=tokens_out,
            stop_reason="planner_error",
            used_fallback=True,
        )


def _plan_status(plan: SearchPlan | None) -> str:
    if plan is None:
        return "không lập được kế hoạch"
    return f"{len(plan.queries)} truy vấn" if plan.queries else "không cần tra cứu"
