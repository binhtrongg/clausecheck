"""Price of a token-billed model, with the provider's peak-hour surcharge."""

from dataclasses import dataclass
from datetime import datetime

PER_MILLION = 1_000_000
# DeepSeek peak windows, UTC, Monday to Friday. Public holidays are not modelled, which can
# only overstate the cost.
PEAK_HOURS = frozenset({1, 2, 3, 6, 7, 8, 9})
WEEKDAYS = 5


@dataclass(frozen=True)
class TokenPrice:
    """USD per million tokens, off-peak."""

    input: float
    output: float
    peak_multiplier: float = 1.0

    def multiplier(self, at: datetime) -> float:
        peak = at.weekday() < WEEKDAYS and at.hour in PEAK_HOURS
        return self.peak_multiplier if peak else 1.0

    def cost(self, input_tokens: int, output_tokens: int, multiplier: float) -> float:
        total = input_tokens * self.input + output_tokens * self.output
        return total * multiplier / PER_MILLION
