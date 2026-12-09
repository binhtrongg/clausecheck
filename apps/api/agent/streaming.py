"""Hold back the end of a streamed text when it may be the start of a placeholder.

The guard replaces a value with `[PHONE_1]`; the answer is restored on the way out. A stream
may cut that token in two (`[PHO` then `NE_1]`), so a trailing `[` that could still become a
placeholder waits for the next piece. Anything else goes out at once.
"""

import re
from collections.abc import Callable

# The start of "[KIND_n]" that has not closed yet: "[", "[PHO", "[PHONE_", "[PHONE_12".
_OPEN_PLACEHOLDER = re.compile(r"\[[A-Z]*(?:_\d*)?$")


class PlaceholderTail:
    def __init__(self, restore: Callable[[str], str] | None) -> None:
        self._restore = restore
        self._held = ""

    def feed(self, piece: str) -> str:
        """The text that may go out now, restored."""
        text = self._held + piece
        if self._restore is None:
            return text
        cut = _OPEN_PLACEHOLDER.search(text)
        self._held = text[cut.start() :] if cut else ""
        ready = text[: cut.start()] if cut else text
        return self._restore(ready)

    def flush(self) -> str:
        """What is still held when the stream ends: it was never a placeholder."""
        text, self._held = self._held, ""
        return self._restore(text) if self._restore else text
