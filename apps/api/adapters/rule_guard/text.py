"""Text normalisation the rules rely on."""

import re
import unicodedata
from functools import lru_cache

# Zero-width and direction-control characters, the soft hyphen, and control characters other
# than tab, line feed and carriage return.
_HIDDEN = re.compile("[​-‏‪-‮⁠-⁤⁦-⁩﻿­\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def strip_hidden(text: str) -> tuple[str, int]:
    """The text without hidden characters, and how many were removed."""
    cleaned, removed = _HIDDEN.subn("", text)
    return unicodedata.normalize("NFC", cleaned), removed


@lru_cache(maxsize=4096)
def _fold_char(char: str) -> str:
    if char in "đĐ":
        return "d"
    return unicodedata.normalize("NFKD", char)[0].lower()


def fold(text: str) -> str:
    """Lower case without diacritics, one character for each of the NFC text.

    Because the length is kept, a match in the folded text points at the same place in the
    original, and people who type Vietnamese without diacritics are matched too.
    """
    return "".join(_fold_char(char) for char in text)
