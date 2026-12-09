"""InputGuard port: check a text before it goes anywhere, and mask personal data in it.

A decision carries rule codes and counts, never the text that matched, so it is safe to emit
as an event and to log.
"""

import re
from dataclasses import dataclass
from typing import Literal, Protocol

GuardAction = Literal["allow", "block", "mask"]
# Where the text came from. Text of a file may legitimately look like an attack, so the
# rules treat it more gently than a question.
GuardSource = Literal["question", "file_text"]

_PLACEHOLDER = re.compile(r"\[([A-Z]+_\d+)\]")


@dataclass(frozen=True)
class GuardFlag:
    rule: str
    count: int


@dataclass(frozen=True)
class GuardDecision:
    action: GuardAction
    # What may be sent to a provider. Empty when the action is block.
    masked_text: str
    flags: tuple[GuardFlag, ...] = ()


class PlaceholderMap:
    """Placeholders of one session: the same value always gets the same placeholder.

    It lives in memory only. Replaying the stored messages in order rebuilds it exactly, because
    the numbering follows the order in which values first appear.
    """

    def __init__(self) -> None:
        self._by_value: dict[tuple[str, str], str] = {}
        self._originals: dict[str, str] = {}
        self._counts: dict[str, int] = {}

    def placeholder(self, kind: str, key: str, original: str) -> str:
        """The placeholder of a value; `key` is its normal form, `original` how it was written."""
        known = self._by_value.get((kind, key))
        if known is not None:
            return known
        number = self._counts.get(kind, 0) + 1
        self._counts[kind] = number
        placeholder = f"[{kind}_{number}]"
        self._by_value[(kind, key)] = placeholder
        self._originals[placeholder] = original
        return placeholder

    def restore(self, text: str) -> str:
        """Put the original values back. A placeholder this session never made stays as is."""
        return _PLACEHOLDER.sub(lambda m: self._originals.get(m[0], m[0]), text)


class InputGuard(Protocol):
    async def check(
        self, text: str, source: GuardSource, session: PlaceholderMap
    ) -> GuardDecision: ...

    def mask(self, text: str, session: PlaceholderMap) -> str:
        """Only the masking, for text that was already checked, such as stored history."""
        ...
