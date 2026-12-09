"""The numbers of a shipping run: recall of the context, tool counts, quantiles, token check."""

import asyncio
from datetime import UTC, datetime

from eval.runners.delivery import TimedSink
from eval.runners.report import (
    AnswerRecord,
    QuestionResult,
    SearchRecord,
    TokenCheck,
    ToolCallRecord,
)
from eval.runners.shipping_report import _quantile, calc_calls, recall
from eval.runners.shipping_run import TOKEN_LINE

from events.schema import BlockDelta, TextDelta


def answer(context: list[int], tools: list[str]) -> AnswerRecord:
    search = SearchRecord(
        tool_calls=[ToolCallRecord(name=n, argument="", articles=[]) for n in tools],
        planner_calls=1,
        input_tokens=0,
        output_tokens=0,
        stop_reason="enough",
        used_fallback=False,
    )
    return AnswerRecord(
        id="q",
        text="",
        citations=[],
        ungrounded=[],
        rejected_text=None,
        llm_calls=1,
        input_tokens=0,
        output_tokens=0,
        attachment_ignored=False,
        context=context,
        search=search,
    )


def result(context: list[int]) -> QuestionResult:
    return QuestionResult(
        id="q",
        group="A",
        expected=[1, 2],
        ranked=[],
        label_verified=False,
        answer=answer(context, []),
    )


def test_recall_is_the_share_of_wanted_articles_that_reached_the_context() -> None:
    assert recall(result([1, 9]), [1, 2]) == 0.5
    assert recall(result([1, 2]), []) is None


def test_only_calculator_calls_are_counted_as_calculations() -> None:
    assert calc_calls(answer([], ["search_law", "calc_severance", "calc_leave"])) == 2


def test_a_quantile_of_nothing_is_a_dash() -> None:
    assert _quantile([], 0.5) == "-"
    assert _quantile([1.0, 2.0, 9.0], 0.5) == "2.0"


def test_the_token_line_of_the_adapter_parses_into_a_check() -> None:
    line = "deepseek-flash: tokens estimated 4174 in, 583 out; counted 4289 in, 2447 out"
    found = TOKEN_LINE.search(line)
    assert found is not None
    check = TokenCheck(
        estimated_input=int(found["ei"]),
        estimated_output=int(found["eo"]),
        counted_input=int(found["ci"]),
        counted_output=int(found["co"]),
    )
    assert (check.estimated_output, check.counted_output) == (583, 2447)


def test_the_timed_sink_stamps_only_the_first_text() -> None:
    sink = TimedSink()
    assert sink.first_text_at is None
    event = BlockDelta(
        seq=1, ts=datetime(2026, 12, 9, tzinfo=UTC), run_id="r", id="b", delta=TextDelta(text="a")
    )
    asyncio.run(sink.emit(event))
    first = sink.first_text_at
    asyncio.run(sink.emit(event))
    assert first is not None and sink.first_text_at == first and len(sink.events) == 2
