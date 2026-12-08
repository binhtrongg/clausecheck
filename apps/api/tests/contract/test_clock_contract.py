"""Contract tests shared by every Clock adapter. Add new adapters to ADAPTERS."""

from collections.abc import Callable
from datetime import timedelta

import pytest

from adapters.system_clock import SystemClock
from ports.clock import Clock

ADAPTERS: list[Callable[[], Clock]] = [SystemClock]


@pytest.fixture(params=ADAPTERS, ids=["system"])
def clock(request: pytest.FixtureRequest) -> Clock:
    factory: Callable[[], Clock] = request.param
    return factory()


def test_now_is_timezone_aware_utc(clock: Clock) -> None:
    now = clock.now()
    assert now.utcoffset() == timedelta(0)
