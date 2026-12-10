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
    # Input served from the provider's prompt cache; None charges it as any input.
    cache_hit_input: float | None = None

    def multiplier(self, at: datetime) -> float:
        peak = at.weekday() < WEEKDAYS and at.hour in PEAK_HOURS
        return self.peak_multiplier if peak else 1.0

    def cost(
        self, input_tokens: int, output_tokens: int, multiplier: float, cache_hit_tokens: int = 0
    ) -> float:
        """`cache_hit_tokens` are part of `input_tokens`, not in addition to them."""
        cached_price = self.input if self.cache_hit_input is None else self.cache_hit_input
        total = (input_tokens - cache_hit_tokens) * self.input + output_tokens * self.output
        total += cache_hit_tokens * cached_price
        return total * multiplier / PER_MILLION
