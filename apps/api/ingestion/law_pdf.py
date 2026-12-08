"""Read the official consolidated law PDF and separate body text from footnotes.

The Công báo PDF uses distinct font sizes:
- 14 pt: body text of the law,
- 9 pt: footnote marker inside the body (e.g. "1.44": clause 1, footnote 44),
- 8 pt: footnote number at the bottom of a page,
- 12 pt: footnote text at the bottom of a page,
- page header "CÔNG BÁO/Số 131/Ngày 28-02-2026 N" is dropped.

Body lines keep inline markers as "[[FN:44]]" so the parser can attach them to the clause
they belong to.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pdfplumber

PAGE_HEADER = re.compile(r"^CÔNG BÁO/Số 131/Ngày 28-02-2026\s+\d+$")
MARKER_TOKEN = "[[FN:{n}]]"
FOOTNOTE_NUMBER_SIZE = 8.0
MARKER_SIZE_MAX = 10.5
FOOTNOTE_TEXT_SIZE_MAX = 12.5


@dataclass
class PdfContent:
    body_lines: list[str] = field(default_factory=list)
    footnotes: dict[int, str] = field(default_factory=dict)


def _lines_from_words(
    words: Iterable[dict[str, Any]], tolerance: float = 2.5
) -> list[list[dict[str, Any]]]:
    """Group words into visual lines. Superscript markers sit a point or two off the baseline,
    so a word joins the current line while its top is within `tolerance` of the line's top."""
    lines: list[list[dict[str, Any]]] = []
    for w in sorted(words, key=lambda w: (w["top"], w["x0"])):
        if lines and abs(w["top"] - lines[-1][0]["top"]) <= tolerance:
            lines[-1].append(w)
        else:
            lines.append([w])
    return [sorted(ln, key=lambda w: w["x0"]) for ln in lines]


def _merge_split_digits(line: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Join small-font digits that touch each other ("2" + "2" -> "22"), which happens
    when a multi-digit footnote number is drawn as separate glyph runs."""
    merged: list[dict[str, Any]] = []
    for w in line:
        is_small_digit = w["size"] <= MARKER_SIZE_MAX and w["text"].isdigit()
        if (
            merged
            and is_small_digit
            and merged[-1].get("_small")
            and w["x0"] - merged[-1]["x1"] < w["size"] * 0.6
        ):
            prev = dict(merged[-1])
            prev["text"] = prev["text"] + w["text"]
            prev["x1"] = w["x1"]
            merged[-1] = prev
            continue
        item = dict(w)
        item["_small"] = is_small_digit
        merged.append(item)
    return merged


def _text_of_line(line: list[dict[str, Any]]) -> str:
    """Join words; a small-font digit after body text becomes a [[FN:n]] marker token."""
    tokens: list[str] = []
    for i, w in enumerate(_merge_split_digits(line)):
        text = unicodedata.normalize("NFC", w["text"])
        if i > 0 and w["size"] <= MARKER_SIZE_MAX and text.isdigit():
            tokens.append(MARKER_TOKEN.format(n=int(text)))
        else:
            tokens.append(text)
    return " ".join(tokens)


def read_pdf(path: Path) -> PdfContent:
    content = PdfContent()
    current_footnote: int | None = None

    with pdfplumber.open(str(path)) as pdf:
        for page in pdf.pages:
            words = page.extract_words(extra_attrs=["size"], keep_blank_chars=False)
            lines = [
                ln
                for ln in _lines_from_words(words)
                if not PAGE_HEADER.match(" ".join(w["text"] for w in ln))
            ]
            # Footnotes sit below the last body line on the page, so only small lines
            # under that line count as footnote zone. Small body lines above it stay body.
            body_bottom = max(
                (
                    ln[0]["top"]
                    for ln in lines
                    if max(w["size"] for w in ln) > FOOTNOTE_TEXT_SIZE_MAX
                ),
                default=float("inf"),
            )
            for line in lines:
                text = " ".join(w["text"] for w in line)
                text = unicodedata.normalize("NFC", text).strip()
                if not text:
                    continue

                sizes = [w["size"] for w in line]
                is_footnote_zone = (
                    max(sizes) <= FOOTNOTE_TEXT_SIZE_MAX and line[0]["top"] > body_bottom
                )
                if is_footnote_zone:
                    # Split word by word: a footnote number can sit at the end of the previous line.
                    for w in _merge_split_digits(line):
                        t = unicodedata.normalize("NFC", w["text"])
                        if abs(w["size"] - FOOTNOTE_NUMBER_SIZE) < 0.5 and t.isdigit():
                            current_footnote = int(t)
                            content.footnotes[current_footnote] = ""
                        elif current_footnote is not None:
                            prev = content.footnotes[current_footnote]
                            content.footnotes[current_footnote] = f"{prev} {t}".strip()
                    continue

                body = _text_of_line(line)
                content.body_lines.append(body)
    return content
