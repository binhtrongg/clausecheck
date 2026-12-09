"""Measure the answer the user gets: the delivery configuration, streaming included.

By default the runners use the delivery settings, so the answer is what the user would have
seen: the pieces of the stream joined, with the closing note if the citations could not be
verified. `--whole-answer` keeps the older path (checked whole, asked again once, replaced by a
refusal if it still cites nothing); reports made that way are not comparable with the new ones.
"""

import argparse
import time

from adapters.fakes.event_sink import RecordingEventSink
from agent.answer import Answer
from events.schema import BlockDelta, BlockStart, Event, StepBlock, TextDelta

WHOLE_ANSWER_HELP = (
    "legacy path: no streaming, the answer is checked whole and asked again once. "
    "Not comparable with reports of the delivery configuration."
)


def add_delivery_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--whole-answer", action="store_true", help=WHOLE_ANSWER_HELP)


def streaming_for(args: argparse.Namespace) -> bool:
    """Delivery default: on, unless the legacy path was asked for."""
    return not bool(args.whole_answer)


def shown_text(sink: RecordingEventSink) -> str:
    """The text a client would have received: the text deltas, joined in order."""
    return "".join(
        event.delta.text
        for event in sink.events
        if isinstance(event, BlockDelta) and isinstance(event.delta, TextDelta)
    )


def answer_text(answer: Answer, sink: RecordingEventSink) -> str:
    """What was shown when the answer was streamed; the pipeline's own text otherwise."""
    return shown_text(sink) if answer.streamed else answer.text


def step_kinds(sink: RecordingEventSink) -> list[str]:
    """The steps a client would have seen, in order, to keep with the answer."""
    return [
        event.block.kind
        for event in sink.events
        if isinstance(event, BlockStart) and isinstance(event.block, StepBlock)
    ]


class TimedSink(RecordingEventSink):
    """Keeps the events and when the first text of the answer arrived."""

    def __init__(self) -> None:
        super().__init__()
        self.first_text_at: float | None = None

    async def emit(self, event: Event) -> None:
        is_text = isinstance(event, BlockDelta) and isinstance(event.delta, TextDelta)
        if is_text and self.first_text_at is None:
            self.first_text_at = time.monotonic()
        await super().emit(event)
