"""Recording event sink: keeps every emitted event so tests can assert on them."""

from events.schema import Event


class RecordingEventSink:
    def __init__(self) -> None:
        self.events: list[Event] = []

    async def emit(self, event: Event) -> None:
        self.events.append(event)
