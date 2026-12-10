"""Keep what a run says, so that it can be stored even if the run ends early."""

from agent.timings import StageTimings
from events.schema import (
    BlockDelta,
    BlockStart,
    CitationBlock,
    ErrorEvent,
    Event,
    RunStop,
    StatusDelta,
    TextDelta,
)
from ports.conversation_repository import CitationRef
from ports.event_sink import EventSink


class TranscriptSink:
    """Passes every event on and remembers the answer text and the citations."""

    def __init__(self, inner: EventSink, timings: StageTimings | None = None) -> None:
        self._inner = inner
        self._timings = timings or StageTimings()
        self._text: list[str] = []
        self.citations: list[CitationRef] = []
        # As the search steps reported them; a dict keeps the order without repeats.
        self.article_ids: dict[int, None] = {}
        # True once the run has said its last word; nothing may be sent after that.
        self.finished = False

    @property
    def text(self) -> str:
        return "".join(self._text)

    async def emit(self, event: Event) -> None:
        if isinstance(event, BlockDelta) and isinstance(event.delta, TextDelta):
            self._text.append(event.delta.text)
            self._timings.first_text()
        elif isinstance(event, BlockDelta) and isinstance(event.delta, StatusDelta):
            self.article_ids.update(dict.fromkeys(event.delta.article_ids or ()))
        # An unverified citation is not stored: a reloaded answer must not show it as one.
        elif (
            isinstance(event, BlockStart)
            and isinstance(event.block, CitationBlock)
            and not event.block.unverified
        ):
            block = event.block
            self.citations.append(CitationRef(block.law_id, block.article_no, block.clause_no))
        elif isinstance(event, RunStop | ErrorEvent):
            self.finished = True
        await self._inner.emit(event)
