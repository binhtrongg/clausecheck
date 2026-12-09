"""The steps of a run as the client sees them: wording, status, and one id per step."""

from adapters.fakes.event_sink import RecordingEventSink
from adapters.fakes.llm import ScriptedLLM
from events.emitter import RunEmitter
from events.schema import BlockDelta, BlockStart, StatusDelta, StepBlock
from tests.slice.test_agentic import build_agent, emitter_for, search_call

StepRow = tuple[str, str, str, str, str | None, list[int] | None]


def step_story(sink: RecordingEventSink) -> list[StepRow]:
    """(kind, label at start, label at end, detail, status at end, article ids) per step."""
    starts = {
        e.id: e.block
        for e in sink.events
        if isinstance(e, BlockStart) and isinstance(e.block, StepBlock)
    }
    story: list[StepRow] = []
    for event in sink.events:
        if not (isinstance(event, BlockDelta) and isinstance(event.delta, StatusDelta)):
            continue
        block = starts[event.id]
        assert block.status == "running"
        story.append(
            (
                block.kind,
                block.label,
                event.delta.label or "",
                event.delta.text,
                event.delta.step_status,
                event.delta.article_ids,
            )
        )
    return story


async def test_an_agentic_answer_with_two_searches_tells_its_steps_in_order() -> None:
    planner = ScriptedLLM(
        [(search_call(1, "quyền đơn phương"),), (search_call(2, "nghĩa vụ báo trước"),), "xong"]
    )
    sink = RecordingEventSink()
    await (await build_agent(planner)).search("hỏi", emitter_for(sink))
    assert step_story(sink) == SNAPSHOT


def labels_of(sink: RecordingEventSink) -> list[str]:
    return [
        e.block.label
        for e in sink.events
        if isinstance(e, BlockStart) and isinstance(e.block, StepBlock)
    ]


async def test_no_two_steps_of_one_run_carry_the_same_label() -> None:
    planner = ScriptedLLM(
        [(search_call(1, "một"),), (search_call(2, "hai"),), (search_call(3, "ba"),), "xong"]
    )
    sink = RecordingEventSink()
    await (await build_agent(planner)).search("hỏi", emitter_for(sink))
    labels = labels_of(sink)
    assert len(labels) == len(set(labels))


async def test_the_same_run_id_gives_the_same_wording() -> None:
    async def story(run_id: str) -> list[str]:
        sink = RecordingEventSink()
        emitter = RunEmitter(sink, emitter_for(sink)._clock, run_id)
        planner = ScriptedLLM([(search_call(1, "một"),), "xong"])
        await (await build_agent(planner)).search("hỏi", emitter)
        return labels_of(sink)

    assert await story("run-1") == await story("run-1")
    assert any([await story(f"run-{n}") != await story("run-1") for n in range(2, 12)])


SNAPSHOT: list[StepRow] = [
    ("plan", "Đang phân tích câu hỏi", "Phân tích xong", "cần tra 1 lượt", "done", None),
    ("search_law", "Đang tìm: quyền đơn phương", "Tìm được 1 điều", "Điều 2", "done", [2]),
    (
        "evaluate",
        "Đang cân nhắc xem đã đủ căn cứ chưa",
        "Đã cân nhắc xong",
        "cần tra thêm",
        "done",
        None,
    ),
    (
        "search_law",
        "Đang lục lại luật: nghĩa vụ báo trước",
        "Thấy 1 điều đáng xem",
        "Điều 2",
        "done",
        [2],
    ),
    ("evaluate", "Đang đọc các điều vừa tìm", "Đã đọc xong", "đủ căn cứ", "done", None),
]
