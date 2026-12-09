"""Keep what a run says, so that it can be stored even if the run ends early."""

from events.schema import (
    BlockDelta,
    BlockStart,
    CitationBlock,
    ErrorEvent,
    Event,
    RunStop,
    TextDelta,
)
from ports.conversation_repository import CitationRef
from ports.event_sink import EventSink


class TranscriptSink:
    """Passes every event on and remembers the answer text and the citations."""

    def __init__(self, inner: EventSink) -> None:
        self._inner = inner
        self._text: list[str] = []
        self.citations: list[CitationRef] = []
        # True once the run has said its last word; nothing may be sent after that.
        self.finished = False

    @property
    def text(self) -> str:
        return "".join(self._text)

    async def emit(self, event: Event) -> None:
        if isinstance(event, BlockDelta) and isinstance(event.delta, TextDelta):
            self._text.append(event.delta.text)
        elif isinstance(event, BlockStart) and isinstance(event.block, CitationBlock):
            block = event.block
            self.citations.append(CitationRef(block.law_id, block.article_no, block.clause_no))
        elif isinstance(event, RunStop | ErrorEvent):
            self.finished = True
        await self._inner.emit(event)
