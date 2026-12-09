"""Every recorded stream is valid against the event schema and matches the scenarios."""

from pathlib import Path

import pytest
from pydantic import TypeAdapter

from contract.record import FIXTURES_DIR, record_all
from events.schema import BlockStart, BlockStop, ErrorEvent, Event

FIXTURES = sorted(FIXTURES_DIR.glob("*.sse"))
ADAPTER: TypeAdapter[Event] = TypeAdapter(Event)


def _parse(path: Path) -> list[Event]:
    events: list[Event] = []
    for frame in path.read_bytes().decode().split("\r\n\r\n"):
        if not frame or frame.startswith(":"):
            continue
        fields = dict(line.split(": ", 1) for line in frame.split("\r\n"))
        event = ADAPTER.validate_json(fields["data"])
        assert (fields["event"], fields["id"]) == (event.type, str(event.seq))
        events.append(event)
    return events


async def test_fixtures_are_up_to_date() -> None:
    committed = {path.name: path.read_bytes() for path in FIXTURES}
    assert committed == await record_all(), "run: uv run python -m contract.record"


@pytest.mark.parametrize("path", FIXTURES, ids=lambda path: path.stem)
def test_fixture_is_a_well_formed_run(path: Path) -> None:
    events = _parse(path)
    assert [event.seq for event in events] == list(range(1, len(events) + 1))
    started = [event.id for event in events if isinstance(event, BlockStart)]
    assert sorted(started) == sorted(e.id for e in events if isinstance(e, BlockStop))
    assert events[0].type == "run_start"
    assert events[-1].type in ("run_stop", "error")
    for event in events:
        if isinstance(event, ErrorEvent):
            assert event.message


def test_long_and_tools_fixtures_show_pings_and_nesting() -> None:
    assert b": ping - " in (FIXTURES_DIR / "long.sse").read_bytes()
    nested = [e for e in _parse(FIXTURES_DIR / "tools.sse") if isinstance(e, BlockStart)]
    assert any(event.parent_id for event in nested)
