"""The planner with a scripted model: parsing, code-enforced limits, parallel runs, context."""

import asyncio
import json
from collections.abc import Sequence
from datetime import UTC, datetime

import pytest

from adapters.fakes.clock import FixedClock
from adapters.fakes.event_sink import RecordingEventSink
from adapters.fakes.llm import Reply, ScriptedLLM
from agent.agentic import AgenticSearch, SearchOutcome
from agent.answer import AnswerPipeline
from agent.calc.tools import build_calc_tools
from agent.context import AttachmentMeta, RunContext, SearchContext
from agent.graph import SearchLimits
from agent.planned_search import PlannedSearch
from agent.planner import SUBMIT_PLAN, Planner, PlannerSettings
from agent.tools import GetArticleTool, SearchLawTool, Tool, ToolContext, ToolRequest, ToolResult
from app.composition import build_container
from app.config import Settings
from events.emitter import RunEmitter
from events.schema import BlockStart, StepBlock
from ports.llm_client import ChatMessage, LLMResponse, ToolCall, ToolSpec
from tests.slice.support import CATALOG, LAW_ID, build_pipeline

SETTINGS = PlannerSettings((LAW_ID,), max_queries=2, history_messages=2, history_chars=20)
EMPTY = SearchContext((), (), ())


def plan_call(**plan: object) -> tuple[ToolCall, ...]:
    return (ToolCall("p", SUBMIT_PLAN, json.dumps(plan)),)


def search(q: str) -> dict[str, object]:
    return {"tool": "search_law", "law_id": LAW_ID, "q": q}


def article(number: int, law_id: str = LAW_ID) -> dict[str, object]:
    return {"tool": "get_article", "law_id": law_id, "article": number}


async def build(
    planner_replies: list[Reply], *, supplement: AgenticSearch | None = None
) -> tuple[PlannedSearch, ScriptedLLM]:
    retriever = (await build_pipeline([])).retriever
    llm = ScriptedLLM(planner_replies)
    get_article = GetArticleTool(CATALOG, {}, law_id=LAW_ID, max_refs=0)
    tools: dict[str, Tool] = {
        "search_law": SearchLawTool(retriever, top_k=1),
        "get_article": get_article,
        **build_calc_tools(get_article.article),
    }
    planned = PlannedSearch(
        Planner(llm, SETTINGS),
        tools,
        retriever,
        law_ids=frozenset({LAW_ID}),
        max_queries=2,
        fallback_top_k=2,
        supplement=supplement,
    )
    return planned, llm


def emitter() -> tuple[RunEmitter, RecordingEventSink]:
    sink = RecordingEventSink()
    return RunEmitter(sink, FixedClock(datetime(2026, 12, 9, tzinfo=UTC)), "r"), sink


def kinds(sink: RecordingEventSink) -> list[str]:
    return [
        e.block.kind
        for e in sink.events
        if isinstance(e, BlockStart) and isinstance(e.block, StepBlock)
    ]


async def test_queries_run_and_their_articles_are_merged_after_one_planner_call() -> None:
    planned, llm = await build([plan_call(intent="legal_qa", queries=[search("một"), article(2)])])
    out_emitter, sink = emitter()
    outcome = await planned.search("hỏi", out_emitter, EMPTY)
    assert len(llm.requests) == 1 and outcome.planner_calls == 1
    assert {a.article_no for a in outcome.articles} >= {2}
    assert outcome.intent == "legal_qa" and outcome.stop_reason == "enough"
    assert kinds(sink) == ["plan", "search_law", "get_article"]
    assert [r.name for r in outcome.tool_calls] == ["search_law", "get_article"]


async def test_a_plan_that_does_not_parse_falls_back_to_dense_search() -> None:
    for reply in (
        "không phải kế hoạch",
        plan_call(intent="whatever"),
        (ToolCall("p", "other", "{}"),),
    ):
        planned, _ = await build([reply])
        outcome = await planned.search("hỏi", emitter()[0], EMPTY)
        assert outcome.used_fallback and outcome.stop_reason == "planner_error"
        assert outcome.articles


async def test_a_query_needs_its_own_argument() -> None:
    planned, _ = await build(
        [plan_call(intent="legal_qa", queries=[{"tool": "search_law", "law_id": LAW_ID}])]
    )
    assert (await planned.search("hỏi", emitter()[0], EMPTY)).used_fallback


async def test_out_of_scope_and_chitchat_run_no_tool_whatever_the_plan_asks() -> None:
    for intent in ("out_of_scope", "chitchat"):
        planned, _ = await build([plan_call(intent=intent, queries=[search("x"), article(2)])])
        outcome = await planned.search("hỏi", emitter()[0], EMPTY)
        assert outcome.articles == () and outcome.tool_calls == ()


async def test_code_drops_unknown_laws_extra_queries_and_calculators_off_intent() -> None:
    calc = {"tool": "calc_leave", "arguments": '{"condition":"binh_thuong","months_worked":12}'}
    planned, _ = await build(
        [
            plan_call(
                intent="legal_qa",
                queries=[article(1, "other-law"), search("a"), search("b")],
                calc=calc,
            )
        ]
    )
    outcome = await planned.search("hỏi", emitter()[0], EMPTY)
    assert [r.name for r in outcome.tool_calls] == ["search_law", "search_law"]
    assert outcome.calculations == ()


async def test_a_calc_plan_runs_the_calculator_and_keeps_its_text() -> None:
    args = '{"condition":"binh_thuong","months_worked":60}'
    planned, _ = await build(
        [plan_call(intent="calc", calc={"tool": "calc_leave", "arguments": args})]
    )
    outcome = await planned.search("hỏi", emitter()[0], EMPTY)
    (text,) = outcome.calculations
    assert "13 ngày" in text


async def test_calculator_arguments_that_do_not_fit_are_skipped() -> None:
    bad = {"tool": "calc_leave", "arguments": "{}"}
    planned, _ = await build([plan_call(intent="calc", queries=[search("a")], calc=bad)])
    outcome = await planned.search("hỏi", emitter()[0], EMPTY)
    assert outcome.calculations == () and len(outcome.tool_calls) == 1


class MeetingTool:
    """Each call finishes only once the other call has started: running them in turn hangs."""

    spec = ToolSpec(name="search_law", description="", parameters={})

    def __init__(self) -> None:
        self._count = 0
        self._both = asyncio.Event()

    def parse(self, arguments: str) -> ToolRequest | None:
        return ToolRequest("search_law", "x", arguments)

    async def run(self, request: ToolRequest, ctx: ToolContext) -> ToolResult:
        self._count += 1
        if self._count == 2:
            self._both.set()
        await self._both.wait()
        return ToolResult(())


async def test_queries_really_run_at_the_same_time() -> None:
    planned, _ = await build([plan_call(intent="legal_qa", queries=[search("a"), search("b")])])
    planned._tools = {"search_law": MeetingTool()}  # noqa: SLF001
    outcome = await asyncio.wait_for(planned.search("hỏi", emitter()[0], EMPTY), timeout=2)
    assert len(outcome.tool_calls) == 2


async def test_the_planner_sees_recent_turns_flags_and_file_metadata_only() -> None:
    planned, llm = await build([plan_call(intent="legal_qa", queries=[search("a")])])
    context = SearchContext(
        history=[
            ChatMessage(role="user", content="câu rất cũ không được thấy"),
            ChatMessage(role="user", content="thử việc " + "x" * 50),
            ChatMessage(role="assistant", content="tối đa 60 ngày " + "y" * 50),
        ],
        attachments=(AttachmentMeta(pages=3, tokens=900),),
        flags=("injection_override",),
    )
    await planned.search("thế còn thời gian báo trước?", emitter()[0], context)
    system, user = llm.requests[0]
    assert system.role == "system"
    text = user.content
    assert "câu rất cũ" not in text and "thử việc " in text
    assert "x" * 30 not in text  # each turn is cut to history_chars
    assert "3 trang" in text and "injection_override" in text
    assert "thế còn thời gian báo trước?" in text


async def test_the_planner_tool_offers_the_plan_schema_only() -> None:
    seen: list[list[str]] = []

    class Spy(ScriptedLLM):
        async def choose_tools(
            self, messages: Sequence[ChatMessage], tools: Sequence[ToolSpec]
        ) -> LLMResponse:
            seen.append([t.name for t in tools])
            return await super().choose_tools(messages, tools)

    planner = Planner(Spy([plan_call(intent="chitchat")]), SETTINGS)
    await planner.plan("chào", EMPTY)
    assert seen == [[SUBMIT_PLAN]]


async def test_the_old_loop_supplements_only_when_the_plan_found_nothing() -> None:
    loop_llm = ScriptedLLM([(ToolCall("c", "get_article", '{"article_no": 2}'),), "xong"])
    retriever = (await build_pipeline([])).retriever
    loop_tools: dict[str, Tool] = {
        "get_article": GetArticleTool(CATALOG, {}, law_id=LAW_ID, max_refs=0)
    }
    loop = AgenticSearch(loop_llm, loop_tools, retriever, fallback_top_k=2, limits=SearchLimits())
    planned, _ = await build([plan_call(intent="legal_qa", queries=[article(99)])], supplement=loop)
    outcome = await planned.search("hỏi", emitter()[0], EMPTY)
    assert [a.article_no for a in outcome.articles] == [2]
    assert outcome.planner_calls == 3 and outcome.intent == "legal_qa"

    found, _ = await build(
        [plan_call(intent="legal_qa", queries=[article(2)])],
        supplement=AgenticSearch(
            ScriptedLLM([]), loop_tools, retriever, fallback_top_k=2, limits=SearchLimits()
        ),
    )
    assert (await found.search("hỏi", emitter()[0], EMPTY)).planner_calls == 1


async def test_the_answer_cites_what_the_plan_found_and_never_sends_file_text_to_the_planner() -> (
    None
):
    planned, planner_llm = await build(
        [plan_call(intent="legal_qa", queries=[article(2)], needs_attachment=True)]
    )
    base = await build_pipeline([])
    answering = ScriptedLLM(["Theo hợp đồng [Điều 2]."])
    pipeline = AnswerPipeline(base.retriever, answering, top_k=2, agent=planned)
    from agent.attachments import AttachmentText
    from ports.vision_ocr import PageText

    secret = AttachmentText(1, (PageText(1, "NỘI DUNG HỢP ĐỒNG BÍ MẬT"),))
    out_emitter, _ = emitter()
    answer = await pipeline.run("hỏi", out_emitter, (), RunContext(attachments=(secret,)))
    assert [c.article_no for c in answer.citations] == [2]
    assert "BÍ MẬT" not in "\n".join(m.content for r in planner_llm.requests for m in r)
    assert "BÍ MẬT" in answering.requests[0][-1].content
    assert isinstance(answer.search, SearchOutcome) and answer.search.intent == "legal_qa"


def test_flags_are_off_by_default_and_supplement_needs_both() -> None:
    assert build_container(Settings(), persist_ledger=False).pipeline.agent is None
    on = build_container(Settings(planner=True), persist_ledger=False)
    assert isinstance(on.pipeline.agent, PlannedSearch)
    with pytest.raises(ValueError, match="planner_supplement"):
        build_container(Settings(planner=True, planner_supplement=True), persist_ledger=False)
    both = build_container(
        Settings(planner=True, agentic=True, planner_supplement=True), persist_ledger=False
    )
    assert isinstance(both.pipeline.agent, PlannedSearch)
