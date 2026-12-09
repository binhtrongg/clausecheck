"""Step wording: pairs, determinism, fixed sentences, counts and query shortening."""

import unicodedata
from datetime import UTC, datetime

import pytest
from pydantic import TypeAdapter

from adapters.fakes.clock import FixedClock
from adapters.fakes.event_sink import RecordingEventSink
from events.emitter import RunEmitter
from events.schema import BlockDelta, BlockStart, Event, StatusDelta, StepBlock
from events.step_labels import (
    CALC_NAMES,
    ERROR_LABELS,
    NOTHING_FOUND_DETAIL,
    NOTHING_FOUND_LABEL,
    QUERY_LABEL_CHARS,
    VARIANTS,
    StepName,
    articles_detail,
    evaluate_detail,
    found_articles,
    plan_detail,
    shorten_query,
)
from events.step_narrator import StepNarrator

VARIED_STEPS: tuple[StepName, ...] = ("guard", "plan", "search", "evaluate")


def emitter(run_id: str = "r") -> tuple[RunEmitter, RecordingEventSink]:
    sink = RecordingEventSink()
    return RunEmitter(sink, FixedClock(datetime(2026, 12, 9, tzinfo=UTC)), run_id), sink


def test_every_varied_step_has_five_wordings_and_calc_has_three() -> None:
    assert {step: len(VARIANTS[step]) for step in (*VARIED_STEPS, "calc")} == {
        "guard": 5,
        "plan": 5,
        "search": 5,
        "evaluate": 5,
        "calc": 3,
    }


def test_no_wording_is_shared_between_steps_or_repeated() -> None:
    wordings = [
        text
        for step, variants in VARIANTS.items()
        for variant in variants
        for text in (variant.running, variant.done)
        if step != "calc"
    ]
    assert len(wordings) == len(set(wordings))


@pytest.mark.parametrize("step", ["guard", "plan", "search", "evaluate", "calc"])
async def test_a_step_keeps_its_wording_from_running_to_done(step: StepName) -> None:
    for seed in range(20):
        out, sink = emitter(f"seed-{seed}")
        block_id = await out.begin_step(step, "x")
        await out.end_step(block_id, articles=[3] if step == "search" else None)
        start, delta = sink.events[0], sink.events[1]
        assert isinstance(start, BlockStart) and isinstance(start.block, StepBlock)
        assert isinstance(delta, BlockDelta) and isinstance(delta.delta, StatusDelta)
        assert start.block.status == "running" and delta.delta.step_status == "done"
        assert delta.id == start.id
        index = [v.running.format(subject="x", count="") for v in VARIANTS[step]].index(
            start.block.label
        )
        expected = VARIANTS[step][index].done.format(subject="x", count=found_articles(1))
        assert delta.delta.label == expected


def test_the_same_seed_gives_the_same_wording() -> None:
    def picks(seed: str) -> list[int]:
        narrator = StepNarrator(seed)
        return [narrator.pick("search", "q").variant for _ in range(8)]

    assert picks("abc") == picks("abc")
    assert len({tuple(picks(f"s{n}")) for n in range(10)}) > 1


@pytest.mark.parametrize("step", VARIED_STEPS)
def test_consecutive_steps_of_one_kind_never_share_a_wording(step: StepName) -> None:
    for seed in range(30):
        narrator = StepNarrator(f"s{seed}")
        variants = [narrator.pick(step).variant for _ in range(12)]
        assert all(a != b for a, b in zip(variants, variants[1:], strict=False))
        assert len(set(variants[:5])) == 5  # all five before any is reused


@pytest.mark.parametrize("step", VARIED_STEPS)
async def test_an_error_uses_one_fixed_sentence(step: StepName) -> None:
    labels = set()
    for seed in range(10):
        out, sink = emitter(f"s{seed}")
        block_id = await out.begin_step(step, "q")
        await out.end_step(block_id, status="error")
        delta = sink.events[1]
        assert isinstance(delta, BlockDelta) and isinstance(delta.delta, StatusDelta)
        assert delta.delta.step_status == "error"
        labels.add(delta.delta.label)
    assert labels == {ERROR_LABELS[step]}


async def test_a_step_whose_body_raises_ends_as_an_error_and_is_closed() -> None:
    out, sink = emitter()
    with pytest.raises(RuntimeError):
        async with out.step("search", "q"):
            raise RuntimeError("boom")
    kinds = [event.type for event in sink.events]
    assert kinds == ["block_start", "block_delta", "block_stop"]
    delta = sink.events[1]
    assert isinstance(delta, BlockDelta) and isinstance(delta.delta, StatusDelta)
    assert delta.delta.step_status == "error" and delta.delta.label == ERROR_LABELS["search"]


async def test_a_fixed_sentence_is_sent_as_it_is() -> None:
    out, sink = emitter()
    block_id = await out.begin_step("guard")
    await out.end_step_with(block_id, "Câu hỏi bị chặn", "", "error")
    await out.end_step(block_id)  # a second ending is ignored
    deltas = [e for e in sink.events if isinstance(e, BlockDelta)]
    assert len(deltas) == 1
    assert isinstance(deltas[0].delta, StatusDelta) and deltas[0].delta.label == "Câu hỏi bị chặn"


@pytest.mark.parametrize(
    ("numbers", "label_has", "detail"),
    [
        ([], None, NOTHING_FOUND_DETAIL),
        ([36], "1 điều", "Điều 36"),
        ([36, 35], "2 điều", "Điều 36 và Điều 35"),
        ([36, 35, 34], "3 điều", "Điều 36, Điều 35 và 1 điều khác"),
        ([1, 2, 3, 4, 5], "5 điều", "Điều 1, Điều 2 và 3 điều khác"),
    ],
)
async def test_found_articles_are_counted_from_the_retrieval_result(
    numbers: list[int], label_has: str | None, detail: str
) -> None:
    out, sink = emitter()
    block_id = await out.begin_step("search", "q")
    await out.end_step(block_id, articles=numbers)
    delta = sink.events[1]
    assert isinstance(delta, BlockDelta) and isinstance(delta.delta, StatusDelta)
    assert delta.delta.text == detail
    if label_has is None:
        assert delta.delta.label == NOTHING_FOUND_LABEL
    else:
        assert label_has in (delta.delta.label or "")


async def article_ids_of(numbers: list[int] | None, step: StepName = "search") -> list[int] | None:
    out, sink = emitter()
    block_id = await out.begin_step(step, "q")
    await out.end_step(block_id, articles=numbers)
    delta = sink.events[1]
    assert isinstance(delta, BlockDelta) and isinstance(delta.delta, StatusDelta)
    return delta.delta.article_ids


@pytest.mark.parametrize("numbers", [[], [36], [36, 35], [1, 2, 3, 4, 5]])
@pytest.mark.parametrize("step", ["search", "article", "search_direct"])
async def test_a_done_step_sends_every_found_article_in_retrieval_order(
    numbers: list[int], step: StepName
) -> None:
    assert await article_ids_of(numbers, step) == numbers


async def test_two_turns_each_send_their_own_articles_without_merging() -> None:
    out, sink = emitter()
    for numbers in ([35, 36], [36, 37]):
        block_id = await out.begin_step("search", "q")
        await out.end_step(block_id, articles=numbers)
    sent = [
        e.delta.article_ids
        for e in sink.events
        if isinstance(e, BlockDelta) and isinstance(e.delta, StatusDelta)
    ]
    assert sent == [[35, 36], [36, 37]]


async def test_steps_without_a_search_result_send_no_article_ids() -> None:
    assert await article_ids_of(None) is None
    out, sink = emitter()
    block_id = await out.begin_step("search", "q")
    await out.end_step(block_id, articles=[3], status="error")
    delta = sink.events[1]
    assert isinstance(delta, BlockDelta) and isinstance(delta.delta, StatusDelta)
    assert delta.delta.article_ids is None


def test_details_for_plan_and_evaluate() -> None:
    assert plan_detail(2) == "cần tra 2 lượt"
    assert plan_detail(0) == "không cần tra cứu"
    assert evaluate_detail(True) == "cần tra thêm"
    assert evaluate_detail(False) == "đủ căn cứ"
    assert articles_detail([7]) == "Điều 7"


def test_calc_names_cover_every_calculator() -> None:
    assert set(CALC_NAMES) == {"calc_severance", "calc_overtime", "calc_leave"}


def test_a_short_query_is_kept_as_it_is() -> None:
    assert shorten_query("nghĩa vụ báo trước") == "nghĩa vụ báo trước"


def test_a_query_of_exactly_the_limit_is_not_cut() -> None:
    text = ("từ " * 30)[:QUERY_LABEL_CHARS]
    text = text.rstrip() + "x" * (QUERY_LABEL_CHARS - len(text.rstrip()))
    assert len(text) == QUERY_LABEL_CHARS
    assert shorten_query(text) == text


def test_a_long_query_is_cut_at_a_word_with_an_ellipsis() -> None:
    query = "nghĩa vụ báo trước khi chấm dứt hợp đồng lao động các trường hợp không cần báo trước"
    shortened = shorten_query(query)
    assert shortened.endswith("…")
    head = shortened.removesuffix("…")
    assert len(head) <= QUERY_LABEL_CHARS
    assert query.startswith(head)
    assert query[len(head)] == " "  # cut between words, never inside one
    assert head.endswith("trường hợp không")


def test_a_query_cut_exactly_before_a_space_keeps_the_whole_word() -> None:
    text = "a" * 69 + "b" + " " + "tiếp"
    assert shorten_query(text) == "a" * 69 + "b…"


def test_a_single_long_word_is_cut_without_splitting_an_accent() -> None:
    decomposed = unicodedata.normalize("NFD", "ế" * 100)
    shortened = shorten_query(decomposed, 70)
    assert shortened.endswith("…")
    head = unicodedata.normalize("NFC", shortened.removesuffix("…"))
    assert set(head) == {"ế"}


def test_decomposed_text_is_measured_after_composing() -> None:
    text = unicodedata.normalize("NFD", "đến " * 17).strip()
    assert len(text) > QUERY_LABEL_CHARS  # as typed, too long; composed, it fits
    assert shorten_query(text) == unicodedata.normalize("NFC", text)


def test_the_cut_never_loses_text_it_does_not_mark() -> None:
    query = "một hai ba bốn năm sáu bảy tám chín mười " * 4
    shortened = shorten_query(query)
    head = shortened.removesuffix("…")
    assert shortened != query and query.startswith(head)


def test_old_payloads_without_the_new_fields_are_still_valid() -> None:
    adapter = TypeAdapter(Event)
    start = adapter.validate_python(
        {
            "v": 1,
            "run_id": "r",
            "seq": 1,
            "ts": "2026-01-01T00:00:00Z",
            "type": "block_start",
            "id": "b1",
            "block": {"type": "step", "kind": "search_law", "label": "Đang tìm"},
        }
    )
    status = adapter.validate_python(
        {
            "v": 1,
            "run_id": "r",
            "seq": 2,
            "ts": "2026-01-01T00:00:00Z",
            "type": "block_delta",
            "id": "b1",
            "delta": {"type": "status", "text": "tìm được 1 điều"},
        }
    )
    assert isinstance(start, BlockStart) and isinstance(start.block, StepBlock)
    assert start.block.status == "running"
    assert isinstance(status, BlockDelta) and isinstance(status.delta, StatusDelta)
    assert status.delta.label is None and status.delta.step_status is None


def test_a_status_delta_with_article_ids_round_trips_and_stays_in_the_wire_form() -> None:
    event = TypeAdapter(Event).validate_python(
        {
            "v": 1,
            "run_id": "r",
            "seq": 2,
            "ts": "2026-01-01T00:00:00Z",
            "type": "block_delta",
            "id": "b1",
            "delta": {"type": "status", "text": "Điều 35", "article_ids": [35, 36]},
        }
    )
    assert isinstance(event, BlockDelta) and isinstance(event.delta, StatusDelta)
    assert event.delta.article_ids == [35, 36]
    assert '"article_ids":[35,36]' in event.model_dump_json()
