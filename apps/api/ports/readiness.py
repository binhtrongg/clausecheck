"""ReadinessProbe port: can the service reach one thing it depends on? Never a paid service."""

from typing import Protocol


class ReadinessProbe(Protocol):
    name: str

    async def check(self) -> None:
        """Return if the dependency answers; raise if it does not."""
        ...
