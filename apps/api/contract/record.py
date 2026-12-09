"""Record one SSE stream per scenario: uv run python -m contract.record

Ids and times are fixed, so the files only change when the protocol or a scenario does.
"""

import asyncio
from datetime import UTC, datetime
from pathlib import Path

from sse_starlette import ServerSentEvent

from adapters.fakes.clock import FixedClock
from contract.mock import scenarios
from contract.mock.chat import ListSink, to_sse
from events.emitter import RunEmitter

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
AT = datetime(2026, 1, 1, tzinfo=UTC)
START_REMAINING = 20
# In the long run a keep-alive comment arrives after every this many events.
EVENTS_PER_PING = 4


async def record(name: str, scenario: scenarios.Scenario) -> bytes:
    sink = ListSink()
    emitter = RunEmitter(sink, FixedClock(AT), run_id=f"r_{name}")
    stored = scenario not in scenarios.REJECTED
    await emitter.run_start(f"c_{name}" if stored else None)
    await scenario(scenarios.Run(emitter, START_REMAINING))
    ping = ServerSentEvent(comment=f"ping - {AT}").encode()
    chunks: list[bytes] = []
    for position, event in enumerate(sink.events, start=1):
        chunks.append(to_sse(event).encode())
        if scenario is scenarios.long and position % EVENTS_PER_PING == 0:
            chunks.append(ping)
    return b"".join(chunks)


async def record_all() -> dict[str, bytes]:
    names = {question.removeprefix("mock:"): run for question, run in scenarios.SCENARIOS.items()}
    return {f"{name}.sse": await record(name, run) for name, run in names.items()}


def main() -> None:
    FIXTURES_DIR.mkdir(exist_ok=True)
    for filename, content in asyncio.run(record_all()).items():
        (FIXTURES_DIR / filename).write_bytes(content)


if __name__ == "__main__":
    main()
