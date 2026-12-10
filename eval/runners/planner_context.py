"""How large the planner's context gets with `xref_expand`, estimated offline.

Run in apps/api: `PYTHONPATH=.:../.. uv run python -m eval.runners.planner_context`.

The search graph, prompts, tool schemas and safety net are the real ones. The model is a
script that asks for one search a round, then a calculation, and reports the estimator's
token count; the search tool returns chosen articles of the law. No service is called.
"""

import asyncio
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from adapters.fakes.clock import FixedClock
from adapters.fakes.event_sink import RecordingEventSink
from adapters.fakes.llm import ScriptedLLM
from agent.agentic import AgenticSearch, PromptExtras, SearchOutcome
from agent.calc.tools import build_calc_tools
from agent.context import Recall, SearchContext
from agent.graph import References, SearchLimits
from agent.persona import PERSONA_DAM
from agent.planner_budget import PlannerBudget
from agent.tools import GetArticleTool, SearchLawTool, Tool, ToolContext, ToolRequest, ToolResult
from agent.xref import CrossReferences
from app.config import Settings
from events.emitter import RunEmitter
from ingestion.check.xref import ARTICLES_FILE, load_articles
from ports.llm_client import ChatMessage, LLMResponse, ToolCall, ToolSpec
from retrieval.catalog import ChunkCatalog
from retrieval.search import DenseRetriever, RetrievedArticle

NO_LIMIT = 10_000_000
SEARCHES = 4
PER_SEARCH = 5
FACTS = "Tôi làm 8 tháng, lương 10 triệu, được trợ cấp bao nhiêu? "


@dataclass(frozen=True)
class Scenario:
    name: str
    # Articles the search tool returns, one group per call.
    results: tuple[tuple[int, ...], ...]
    # The articles that the fetched references come from, in order of preference.
    references: tuple[int, ...]
    fetched_per_call: int
    question_chars: int
    with_history: bool
    output_tokens: int


class _ScriptedPlanner(ScriptedLLM):
    """One search a round, then one calculation, then done."""

    def __init__(self, searches: int, output_tokens: int, estimator: PlannerBudget) -> None:
        super().__init__(())
        calc = '{"kind": "mat_viec", "months_worked": 8, "average_salary_vnd": 10000000}'
        self._calls = [
            ToolCall(f"s{n}", "search_law", f'{{"query": "q{n}"}}') for n in range(searches)
        ] + [ToolCall("c", "calc_severance", calc)]
        self._output_tokens = output_tokens
        self._estimator = estimator
        self.inputs: list[int] = []

    async def choose_tools(
        self, messages: Sequence[ChatMessage], tools: Sequence[ToolSpec]
    ) -> LLMResponse:
        self.inputs.append(self._estimator.estimate(messages, tools))
        call = (self._calls.pop(0),) if self._calls else ()
        return LLMResponse(
            text="",
            tool_calls=call,
            input_tokens=self.inputs[-1],
            output_tokens=self._output_tokens,
        )


class _FixedSearch(SearchLawTool):
    def __init__(self, results: list[tuple[RetrievedArticle, ...]]) -> None:
        self._results = results

    async def run(self, request: ToolRequest, ctx: ToolContext) -> ToolResult:
        return ToolResult(self._results.pop(0))


class _NoRetriever(DenseRetriever):
    """The fallback is never reached: the scripted planner does not fail."""

    def __init__(self) -> None:
        self.law_id = "lao-dong-2019"


@dataclass(frozen=True)
class Measured:
    inputs: tuple[int, ...]
    cumulative: tuple[int, ...]
    searches: int
    calculated: bool


def _recall() -> Recall:
    words = "lương " * 100
    return Recall(questions=(words,) * 4, articles=tuple(range(1, 41)), last_answer=words)


async def measure(
    scenario: Scenario,
    *,
    safety_net: bool,
    max_tokens: int | None = None,
    calc_round: bool = False,
) -> Measured:
    """`safety_net` off runs without a budget, to see where it would have been passed."""
    settings = Settings(profile="shipping_v2")
    catalog = ChunkCatalog.load(settings.chunks_file)
    article = GetArticleTool(catalog, {}, law_id=settings.law_id, max_refs=3)
    found = [tuple(a for no in group if (a := article.article(no))) for group in scenario.results]
    search = _FixedSearch(found)
    tools: dict[str, Tool] = {search.spec.name: search, article.spec.name: article}
    tools.update(build_calc_tools(article.article))
    # Every searched article "cites" the preferred ones, so each call can fetch its full share.
    graph = {no: scenario.references for group in scenario.results for no in group}
    xref = CrossReferences(
        graph,
        article.article,
        max_per_call=scenario.fetched_per_call,
        max_chars=settings.xref_max_chars,
    )
    budget = max_tokens or settings.agent_max_planner_tokens
    limits = SearchLimits(
        max_tool_calls=settings.max_search_calls,
        max_planner_tokens=budget if safety_net else NO_LIMIT,
        chars_per_token=settings.llm_chars_per_token,
        preview_chars=settings.agent_preview_chars,
    )
    estimator = PlannerBudget(NO_LIMIT, settings.llm_chars_per_token)
    planner = _ScriptedPlanner(len(scenario.results), scenario.output_tokens, estimator)
    agent = AgenticSearch(
        planner,
        tools,
        _NoRetriever(),
        fallback_top_k=settings.top_k,
        limits=limits,
        with_calc=True,
        extras=PromptExtras(PERSONA_DAM, offtopic_skip=True, followup_context=True),
        references=References(xref if scenario.fetched_per_call else None),
        reserve_calc_round=calc_round,
    )
    outcome = await _search(agent, scenario)
    totals = [sum(planner.inputs[: n + 1]) for n in range(len(planner.inputs))]
    return Measured(
        inputs=tuple(planner.inputs),
        cumulative=tuple(t + (n + 1) * scenario.output_tokens for n, t in enumerate(totals)),
        searches=sum(1 for call in outcome.tool_calls if call.name == "search_law"),
        calculated=bool(outcome.calculations),
    )


async def _search(agent: AgenticSearch, scenario: Scenario) -> SearchOutcome:
    context = None
    if scenario.with_history:
        history = (ChatMessage("user", "hỏi"), ChatMessage("assistant", "đáp"))
        context = SearchContext(history, (), (), _recall())
    emitter = RunEmitter(RecordingEventSink(), FixedClock(datetime(2026, 12, 10, tzinfo=UTC)), "r")
    # The figures stand for the user's; the padding brings the question to its length.
    question = (FACTS + "x" * scenario.question_chars)[: max(scenario.question_chars, len(FACTS))]
    return await agent.search(question, emitter, context)


def lengths() -> dict[int, int]:
    return {a.article_no: len(a.full_text()) for a in load_articles(ARTICLES_FILE)}


def scenarios(sizes: dict[int, int]) -> tuple[Scenario, ...]:
    by_length = sorted(sizes, key=lambda no: -sizes[no])
    longest = tuple(
        tuple(by_length[n * PER_SEARCH : (n + 1) * PER_SEARCH]) for n in range(SEARCHES)
    )
    extra = tuple(by_length[SEARCHES * PER_SEARCH :][: SEARCHES * 3])
    middle = len(by_length) // 2 - SEARCHES * PER_SEARCH // 2
    medians = tuple(
        tuple(by_length[middle + n * PER_SEARCH : middle + (n + 1) * PER_SEARCH])
        for n in range(SEARCHES)
    )
    near = tuple(by_length[middle + SEARCHES * PER_SEARCH :][: SEARCHES * 3])
    return (
        Scenario("xấu nhất, có lấy thêm", longest, extra, 3, 4000, True, 1000),
        Scenario("xấu nhất, không lấy thêm", longest, extra, 0, 4000, True, 1000),
        Scenario("điển hình, 2 lượt tìm", medians[:2], near, 2, 200, False, 400),
        Scenario("điển hình, 4 lượt tìm", medians, near, 2, 200, False, 400),
    )


VARIANTS = (
    ("lưới tắt, không trần", False, False),
    ("lưới bật", True, False),
    ("lưới bật, có vòng tính riêng", True, True),
)


async def report() -> str:
    sizes = lengths()
    ordered = sorted(sizes.values())
    lines = [
        f"độ dài điều (ký tự): trung vị {statistics.median(ordered):.0f}, "
        f"p90 {ordered[int(0.9 * len(ordered))]}, lớn nhất {ordered[-1]}",
    ]
    for scenario in scenarios(sizes):
        for name, safety_net, calc_round in VARIANTS:
            run = await measure(scenario, safety_net=safety_net, calc_round=calc_round)
            lines.append(
                f"{scenario.name} | {name} | "
                f"vào mỗi vòng {list(run.inputs)} | cộng dồn {list(run.cumulative)} | "
                f"tìm {run.searches}, tính {'có' if run.calculated else 'KHÔNG'}"
            )
    return "\n".join(lines)


if __name__ == "__main__":
    print(asyncio.run(report()))
