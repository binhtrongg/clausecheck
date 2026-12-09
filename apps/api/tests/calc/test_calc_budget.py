"""The calculators have a budget of their own: a calculation never costs a search."""

from adapters.fakes.event_sink import RecordingEventSink
from adapters.fakes.llm import ScriptedLLM
from agent.agentic import AgenticSearch, SearchOutcome
from agent.calc.tools import build_calc_tools
from agent.graph import SearchLimits
from agent.planner_prompt import plan_prompt
from agent.tools import GetArticleTool, SearchLawTool, Tool
from ports.llm_client import ToolCall
from retrieval.search import Retriever
from tests.slice.support import CATALOG, LAW_ID, build_pipeline
from tests.slice.test_agentic import emitter_for

SEVERANCE = '{"kind": "thoi_viec", "months_worked": 12, "average_salary_vnd": 10000000}'


def calc(number: int) -> ToolCall:
    return ToolCall(f"k{number}", "calc_severance", SEVERANCE)


def search(number: int) -> ToolCall:
    return ToolCall(f"s{number}", "search_law", '{"query": "hỏi"}')


async def run(replies: list[object], limits: SearchLimits) -> tuple[SearchOutcome, ScriptedLLM]:
    planner = ScriptedLLM(replies)  # type: ignore[arg-type]  # scripted replies of mixed kinds
    retriever: Retriever = (await build_pipeline([])).retriever
    article = GetArticleTool(CATALOG, {}, law_id=LAW_ID, max_refs=0)
    tools: dict[str, Tool] = {
        "search_law": SearchLawTool(retriever, top_k=1),
        "get_article": article,
        **build_calc_tools(article.article),
    }
    agent = AgenticSearch(
        planner, tools, retriever, fallback_top_k=2, limits=limits, with_calc=True
    )
    outcome = await agent.search("hỏi", emitter_for(RecordingEventSink()))
    return outcome, planner


def names(outcome: SearchOutcome) -> list[str]:
    return [call.name for call in outcome.tool_calls]


async def test_a_calculation_does_not_use_up_the_search_budget() -> None:
    limits = SearchLimits(max_tool_calls=1, max_calc_calls=1)
    outcome, planner = await run([(calc(1), search(2))], limits)
    assert names(outcome) == ["calc_severance", "search_law"]
    assert outcome.stop_reason == "tool_limit"  # one search, the limit is one
    assert len(planner.requests) == 1  # both budgets spent: no second round


async def test_a_calculation_is_still_allowed_after_the_searches_are_spent() -> None:
    limits = SearchLimits(max_tool_calls=1, max_calc_calls=1)
    outcome, planner = await run([(search(1),), (calc(2),), "xong"], limits)
    assert names(outcome) == ["search_law", "calc_severance"]
    assert len(planner.requests) == 2
    assert len(outcome.calculations) == 1


async def test_calculations_beyond_their_own_limit_are_refused() -> None:
    limits = SearchLimits(max_tool_calls=3, max_calc_calls=1)
    outcome, _ = await run([(calc(1), calc(2)), "xong"], limits)
    assert names(outcome) == ["calc_severance"]
    assert len(outcome.calculations) == 1


async def test_searches_do_not_borrow_from_the_calculation_budget() -> None:
    limits = SearchLimits(max_tool_calls=1, max_calc_calls=2)
    outcome, _ = await run([(search(1), search(2)), "xong"], limits)
    assert names(outcome) == ["search_law"]


async def test_a_round_in_which_every_call_is_refused_ends_the_loop() -> None:
    limits = SearchLimits(max_tool_calls=1, max_calc_calls=1)
    # After both budgets... the search budget is spent and the calculator is not, so the
    # planner is asked again; it asks for a search again, which is refused, and the loop ends.
    outcome, planner = await run([(search(1),), (search(2),)], limits)
    assert names(outcome) == ["search_law"]
    assert len(planner.requests) == 2


def test_the_planner_is_told_to_call_the_calculator_for_a_money_question() -> None:
    text = plan_prompt("plan-v0", 3, with_calc=True, max_calc_calls=2)
    assert "PHẢI gọi công cụ calc_*" in text
    assert "không tính vào giới hạn tìm kiếm" in text and "tối đa 2 lần" in text
    assert "calc_*" not in plan_prompt("plan-v0", 3)
