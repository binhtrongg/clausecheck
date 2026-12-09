"""Settings of the conversation module, built from configuration."""

from dataclasses import dataclass
from datetime import timedelta


@dataclass(frozen=True)
class Retention:
    """How long after its last activity a conversation is kept."""

    guest: timedelta
    user: timedelta


@dataclass(frozen=True)
class HistoryPolicy:
    max_messages: int
    token_budget: int
    # A rough size estimate: no tokenizer is available for every provider.
    chars_per_token: float
    preview_chars: int


@dataclass(frozen=True)
class ConversationPolicy:
    retention: Retention
    history: HistoryPolicy
    # How long a run may hold a conversation: its deadline plus a margin.
    lock_lease: timedelta
