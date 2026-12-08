"""Estimate a run before spending. The caps themselves are enforced by the usage meter."""

from adapters.providers.pricing import TokenPrice

# Deliberately pessimistic for Vietnamese text, so estimates err on the high side.
CHARS_PER_TOKEN = 2
PER_MILLION = 1_000_000


def estimate_tokens(chars: int) -> int:
    return chars // CHARS_PER_TOKEN


def llm_estimate(prompt_chars: int, max_output_tokens: int, price: TokenPrice) -> float:
    """Worst case of one question: two calls (citation retry), each using all output tokens."""
    one_call = price.cost(estimate_tokens(prompt_chars), max_output_tokens, price.peak_multiplier)
    return 2 * one_call
