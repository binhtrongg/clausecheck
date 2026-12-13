"""The name a user gave an uploaded file, made safe to store and to show again."""

import unicodedata

# Shown back in the chat and in a message's attachment list, so it stays short.
FILENAME_MAX_CHARS = 120
DEFAULT_FILENAME = "file"


def clean_filename(name: str) -> str:
    """Drop control characters (line breaks included), trim, and cut to the limit.

    Never invents a name from the content: an empty result falls back to a plain word.
    """
    printable = "".join(ch for ch in name if not unicodedata.category(ch).startswith("C"))
    return printable.strip()[:FILENAME_MAX_CHARS].strip() or DEFAULT_FILENAME
