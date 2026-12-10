"""The calculators as tools: argument checks, the planner loop and the answer prompt."""

from datetime import UTC, datetime

import pytest

from adapters.fakes.clock import FixedClock
from adapters.fakes.event_sink import RecordingEventSink
from adapters.fakes.llm import ScriptedLLM
from agent.agentic import AgenticSearch
from agent.answer import AnswerPipeline
from agent.calc.arguments import SeveranceArgs
from agent.calc.tools import CalcTool, build_calc_tools
from agent.graph import SearchLimits
from agent.planner_prompt import plan_prompt
from agent.tools import GetArticleTool, Tool, ToolContext
from app.composition import build_container
from app.config import Settings
from events.emitter import RunEmitter
from events.schema import BlockStart, StepBlock
from ports.llm_client import ToolCall
from retrieval.catalog import ChunkCatalog
from tests.slice.support import LAW_ID, build_pipeline, chunk

CATALOG = ChunkCatalog([chunk(46, None, "Điều 46 trợ cấp thôi việc"), chunk(2, None, "hai")])
GOOD = '{"kind": "thoi_viec", "months_worked": 12, "average_salary_vnd": 10000000}'


def _tools() -> dict[str, CalcTool]:
    lookup = GetArticleTool(CATALOG, {}, law_id=LAW_ID, max_refs=0).article
    return build_calc_tools(lookup)


def test_registry_offers_the_three_calculators() -> None:
    assert sorted(_tools()) == ["calc_leave", "calc_overtime", "calc_severance"]


def test_arguments_that_do_not_fit_the_schema_are_refused() -> None:
    tool = _tools()["calc_severance"]
    assert tool.parse(GOOD) is not None
    assert tool.parse("not json") is None
    assert tool.parse('{"kind": "thoi_viec", "months_worked": 12}') is None  # no salary
    assert tool.parse(GOOD.replace("12,", "-1,")) is None
    deducted_too_much = GOOD.replace("}", ', "months_unemployment_insurance": 13}')
    assert tool.parse(deducted_too_much) is None


def test_overtime_needs_a_wage_in_some_form() -> None:
    tool = _tools()["calc_overtime"]
    base = '"day_type": "ngay_thuong", "overtime_hours": 2'
    assert tool.parse("{" + base + "}") is None
    assert tool.parse("{" + base + ', "monthly_salary_vnd": 10000000}') is None
    assert tool.parse("{" + base + ', "hourly_wage_vnd": 50000}') is not None
    monthly = ', "monthly_salary_vnd": 10400000, "monthly_working_hours": 208'
    assert tool.parse("{" + base + monthly + "}") is not None
    assert tool.parse("{" + base + ', "night_hours": 3, "hourly_wage_vnd": 50000}') is None


async def test_run_returns_the_text_and_the_article_it_rests_on() -> None:
    tool = _tools()["calc_severance"]
    request = tool.parse(GOOD)
    assert request is not None
    result = await tool.run(request, ToolContext())
    assert result.calculation is not None
    assert "5.000.000 đồng" in result.calculation
    assert [a.article_no for a in result.articles] == [46]


def test_spec_schema_comes_from_the_argument_model() -> None:
    assert _tools()["calc_severance"].spec.parameters == SeveranceArgs.model_json_schema()


def test_planner_prompt_mentions_calculators_only_when_they_are_offered() -> None:
    assert "calc_*" not in plan_prompt("plan-v0", 3)
    assert "calc_*" in plan_prompt("plan-v0", 3, with_calc=True)


async def test_calculation_reaches_the_answer_and_its_article_can_be_cited() -> None:
    planner = ScriptedLLM([(ToolCall("c1", "calc_severance", GOOD),), "xong"])
    retriever = (await build_pipeline([])).retriever
    tools: dict[str, Tool] = dict(_tools())
    agent = AgenticSearch(
        planner, tools, retriever, fallback_top_k=2, limits=SearchLimits(), with_calc=True
    )
    answering = ScriptedLLM(["Được 5.000.000 đồng [Điều 46]."])
    pipeline = AnswerPipeline(retriever, answering, top_k=2, agent=agent)
    sink = RecordingEventSink()
    clock = FixedClock(datetime(2026, 12, 9, tzinfo=UTC))
    answer = await pipeline.run("hỏi", RunEmitter(sink, clock, "r1"))

    assert [c.article_no for c in answer.citations] == [46]
    prompt = answering.requests[0][-1].content
    assert "Kết quả tính" in prompt
    assert "5.000.000 đồng" in prompt
    kinds = [
        e.block.kind
        for e in sink.events
        if isinstance(e, BlockStart) and isinstance(e.block, StepBlock)
    ]
    assert "calc" in kinds
    assert answer.search is not None
    assert len(answer.search.calculations) == 1


def test_calc_tools_flag_needs_agentic_search() -> None:
    with pytest.raises(ValueError, match="agentic"):
        build_container(Settings(calc_tools=True), persist_ledger=False)
