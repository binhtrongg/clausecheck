"""The round kept for the calculators: when a limit ends the search before any of them ran.

shipping_v2 with a scripted model over the real law; no service is called.
"""

import logging
from collections.abc import Sequence

import pytest
from eval.runners.planner_context import lengths, measure, scenarios

from adapters.fakes.event_sink import RecordingEventSink
from adapters.fakes.llm import ScriptedLLM
from agent.agentic import AgenticSearch, SearchOutcome
from agent.calc_round import CALC_ROUND_MAX_TOKENS, CALC_ROUND_PROMPT, calc_round_messages
from agent.calc_signal import needs_calculation
from agent.context import Recall, SearchContext
from agent.planner_budget import PlannerBudget
from app.composition import Container
from app.config import PROFILES, Settings
from events.schema import BlockStart, StepBlock
from ports.llm_client import ChatMessage, LLMResponse, ToolCall, ToolSpec
from retrieval.search import RetrievedArticle
from tests.slice.test_xref_agent import container_for, emitter, search

ASK = "Tôi làm 8 tháng, lương 10 triệu, bị cắt giảm thì được trợ cấp bao nhiêu?"
NO_ASK = "Công ty cho tôi nghỉ không báo trước có đúng luật không?"
CALC_TOOLS = ["calc_severance", "calc_overtime", "calc_leave"]
CALC = ToolCall(
    "calc",
    "calc_severance",
    '{"kind": "mat_viec", "months_worked": 24, "average_salary_vnd": 10000000}',
)
SEARCHES = [(search(n),) for n in range(1, 5)]
# After the fourth search the planner still has a full round, and here asks for a fifth.
CAPPED = [*SEARCHES, (search(5),)]


async def capped_container(**overrides: object) -> tuple[Container, ScriptedLLM, list[list[str]]]:
    container, llm = await container_for("shipping_v2", **overrides)
    offered: list[list[str]] = []
    choose = llm.choose_tools

    async def record(messages: Sequence[ChatMessage], tools: Sequence[ToolSpec]) -> LLMResponse:
        offered.append([tool.name for tool in tools])
        return await choose(messages, tools)

    setattr(llm, "choose_tools", record)  # noqa: B010 - mypy forbids assigning a method
    return container, llm, offered


async def run(
    container: Container,
    sink: RecordingEventSink,
    question: str = ASK,
    context: SearchContext | None = None,
) -> SearchOutcome:
    agent = container.pipeline.agent
    assert isinstance(agent, AgenticSearch)
    return await agent.search(question, emitter(sink), context)


def step_kinds(sink: RecordingEventSink) -> list[str]:
    return [
        e.block.kind
        for e in sink.events
        if isinstance(e, BlockStart) and isinstance(e.block, StepBlock)
    ]


async def test_the_worst_case_now_reaches_the_calculator() -> None:
    worst = scenarios(lengths())[0]
    before = await measure(worst, safety_net=True)
    after = await measure(worst, safety_net=True, calc_round=True)
    assert (before.searches, before.calculated) == (4, False)
    assert (after.searches, after.calculated) == (4, True)
    assert len(after.inputs) == len(before.inputs) + 1
    assert after.inputs[-1] <= CALC_ROUND_MAX_TOKENS


async def test_the_round_offers_only_the_calculators_and_reports_a_calc_step(
    caplog: pytest.LogCaptureFixture,
) -> None:
    container, llm, offered = await capped_container()
    llm.queue(*CAPPED, (CALC,))
    sink = RecordingEventSink()
    with caplog.at_level(logging.INFO):
        outcome = await run(container, sink)
    assert offered[-1] == CALC_TOOLS and len(offered) == 6
    assert outcome.calculations and outcome.stop_reason == "tool_limit"
    assert outcome.planner_calls == 6
    assert step_kinds(sink)[-1] == "calc"
    system, user = llm.requests[-1]
    assert system.content == CALC_ROUND_PROMPT
    assert user.content.startswith(ASK) and "Các điều đã tìm:" in user.content
    assert "calc round used: calls=1 stop_reason=tool_limit" in caplog.text
    assert "lương" not in caplog.text


async def test_a_round_that_calls_nothing_adds_no_step_and_does_not_repeat() -> None:
    container, llm, offered = await capped_container()
    llm.queue(*CAPPED, "xong", (CALC,))
    sink = RecordingEventSink()
    outcome = await run(container, sink)
    assert len(offered) == 6
    assert not outcome.calculations
    # The fifth search was wanted and dropped; nothing is shown after that evaluation.
    assert step_kinds(sink)[-1] == "evaluate"


async def test_a_question_that_asks_for_no_figure_gets_no_extra_round() -> None:
    container, llm, offered = await capped_container()
    llm.queue(*CAPPED, (CALC,))
    outcome = await run(container, RecordingEventSink(), NO_ASK)
    assert len(offered) == 5 and not outcome.calculations


async def test_no_extra_round_once_a_calculator_has_run() -> None:
    container, llm, offered = await capped_container()
    llm.queue((CALC,), *CAPPED, (CALC,))
    await run(container, RecordingEventSink())
    assert len(offered) == 6 and offered[-1] != CALC_TOOLS


async def test_no_extra_round_while_no_limit_was_reached() -> None:
    container, llm, offered = await capped_container()
    llm.queue((search(1),), "xong", (CALC,))
    await run(container, RecordingEventSink())
    assert len(offered) == 2


async def test_the_token_budget_ending_the_loop_also_gets_the_round() -> None:
    container, llm, offered = await capped_container(agent_max_planner_tokens=1)
    llm.queue((search(1),), (CALC,))
    outcome = await run(container, RecordingEventSink())
    assert offered[-1] == CALC_TOOLS and len(offered) == 2
    assert outcome.calculations and outcome.stop_reason == "token_budget"


async def test_a_follow_up_takes_its_figures_from_the_conversation() -> None:
    container, llm, offered = await capped_container()
    llm.queue(*CAPPED, (CALC,))
    context = SearchContext((), (), (), Recall(questions=(ASK,)))
    outcome = await run(container, RecordingEventSink(), "tính thử giúp tôi", context)
    assert outcome.calculations
    assert "bị cắt giảm" in llm.requests[-1][1].content


async def test_the_request_stays_small_with_every_article_of_the_law() -> None:
    container, _ = await container_for("shipping_v2")
    chunks = container.catalog.chunks
    found = [
        RetrievedArticle(no, 1.0, tuple(c for c in chunks if c.article_no == no))
        for no in sorted({c.article_no for c in chunks})
    ]
    specs = [ToolSpec("calc_severance", "d" * 500, {"x": "y" * 2000})]
    messages = calc_round_messages("q" * 6300, found, specs, 2.3)
    assert PlannerBudget(1, 2.3).estimate(messages, specs) <= CALC_ROUND_MAX_TOKENS


@pytest.mark.parametrize(
    ("question", "earlier"),
    [
        (ASK, ()),
        ("làm thêm 3 tiếng thì được bao nhiêu tiền", ()),
        ("mình làm 11 năm, được mấy ngày phép?", ()),
        ("lương 12.000.000, tính giúp mình trợ cấp", ()),
        ("làm ba năm rồi nghỉ thì được gì?", ()),
        ("tính thử giúp tôi", (ASK,)),
        ("thế nếu tôi làm 8 tháng thôi?", ("lương 10 triệu được trợ cấp bao nhiêu",)),
    ],
)
def test_a_question_with_figures_that_asks_for_a_result(
    question: str, earlier: tuple[str, ...]
) -> None:
    assert needs_calculation(question, earlier)


@pytest.mark.parametrize(
    ("question", "earlier"),
    [
        (NO_ASK, ()),
        ("thử việc tối đa bao nhiêu ngày?", ()),
        ("công ty chậm lương 5 ngày thì làm sao?", ()),
        ("quy định ở Điều 47 là gì?", ()),
        ("còn gì nữa không?", (ASK,)),
        ("cảm ơn", (ASK,)),
    ],
)
def test_a_question_that_asks_for_no_calculation(question: str, earlier: tuple[str, ...]) -> None:
    assert not needs_calculation(question, earlier)


async def test_with_the_flag_off_the_loop_ends_as_before() -> None:
    assert not Settings(profile="shipping").reserve_calc_round
    assert "reserve_calc_round" not in PROFILES["shipping"]
    container, llm, offered = await capped_container(reserve_calc_round=False)
    llm.queue(*CAPPED, (CALC,))
    off = RecordingEventSink()
    outcome = await run(container, off)
    assert len(offered) == 5 and not outcome.calculations
    on_container, on_llm, _ = await capped_container()
    on_llm.queue(*CAPPED, "xong")
    on = RecordingEventSink()
    await run(on_container, on)
    # A declined round leaves the events as they are without the flag.
    assert [e.model_dump_json() for e in on.events] == [e.model_dump_json() for e in off.events]
