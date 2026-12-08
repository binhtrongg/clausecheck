"""EventSink port: emits the events of one agent run (DESIGN section 7)."""

from collections.abc import AsyncIterator
from typing import Protocol

from events.schema import Event


class EventSink(Protocol):
    async def emit(self, event: Event) -> None: ...


class StreamingEventSink(EventSink, Protocol):
    """A sink whose events can be consumed while the run is still producing them."""

    async def close(self) -> None: ...

    def stream(self) -> AsyncIterator[Event]:
        """Yield events in emit order until `close` is called."""
        ...
