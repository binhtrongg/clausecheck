"""Usage of one run, and the meter that counts it."""

from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class LlmCall:
    """Token counts of one call to a language model."""

    input_tokens: int
    output_tokens: int
    # Input tokens the provider served from its prompt cache; 0 when it did not say.
    cache_hit_tokens: int = 0

    @property
    def cache_miss_tokens(self) -> int:
        return self.input_tokens - self.cache_hit_tokens


@dataclass
class RunUsage:
    requests: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    neurons: float = 0.0
    # Requests whose tokens were estimated because the provider never reported them.
    estimated_requests: int = 0
    # Language model calls only, in the order they ended.
    llm_calls: list[LlmCall] = field(default_factory=list)

    @property
    def cache_hit_tokens(self) -> int:
        return sum(call.cache_hit_tokens for call in self.llm_calls)

    @property
    def cache_miss_tokens(self) -> int:
        """Of the language model calls; `input_tokens` also counts embeddings."""
        return sum(call.cache_miss_tokens for call in self.llm_calls)


class RunMeter(Protocol):
    def run_scope(self) -> AbstractContextManager[RunUsage]:
        """Count one run on its own."""
        ...
