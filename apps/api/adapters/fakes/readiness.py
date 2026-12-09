"""A probe that answers as told, for tests."""

import asyncio


class FakeProbe:
    def __init__(self, name: str, *, fails: bool = False, delay_s: float = 0.0) -> None:
        self.name = name
        self._fails = fails
        self._delay_s = delay_s

    async def check(self) -> None:
        await asyncio.sleep(self._delay_s)
        if self._fails:
            raise ConnectionError("down")
