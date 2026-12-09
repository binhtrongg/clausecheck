"""Usage of one run, and the meter that counts it."""

from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Protocol


@dataclass
class RunUsage:
    requests: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    neurons: float = 0.0
    # Requests whose tokens were estimated because the provider never reported them.
    estimated_requests: int = 0


class RunMeter(Protocol):
    def run_scope(self) -> AbstractContextManager[RunUsage]:
        """Count one run on its own."""
        ...
