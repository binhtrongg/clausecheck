"""EventSink port: emits the events of one agent run.

It takes a plain mapping for now. Step 3 replaces it with the Pydantic union from DESIGN section 7.
"""

from collections.abc import Mapping
from typing import Any, Protocol


class EventSink(Protocol):
    async def emit(self, run_id: str, event: Mapping[str, Any]) -> None: ...
