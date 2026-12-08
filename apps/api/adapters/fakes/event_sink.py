"""Recording event sink: keeps every emitted event so tests can assert on them."""

from collections.abc import Mapping
from typing import Any


class RecordingEventSink:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, Any]]] = []

    async def emit(self, run_id: str, event: Mapping[str, Any]) -> None:
        self.events.append((run_id, dict(event)))
