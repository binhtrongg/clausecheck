"""Code checks that support grading.

Numeric calculation answers are graded in code (golden_models.Tolerance).
Clarify answers (e.g. q209) are graded primarily by the LLM judge, using the label's
key_points as the rubric. states_money_amount only raises a warning flag for them: it
is a heuristic and must never decide pass or fail.
"""

from __future__ import annotations

import re
import unicodedata

_UNIT = r"(?:đồng|vnđ|vnd|triệu|nghìn|ngàn|tỷ(?!\s+(?:lệ|số))|tr|đ|k)(?!\w)"
_NUMBER_WORD = r"(?:một|hai|ba|bốn|năm|lăm|sáu|bảy|tám|chín|mười|mươi|trăm|chục)"
_MONEY = re.compile(
    rf"\d\s*{_UNIT}"
    # Grouped or long digit runs are amounts even without a unit.
    r"|(?<![\d/])\d{1,3}(?:[.,]\d{3}){2,}(?!\d)"
    r"|(?<![\d/])\d{7,}(?![\d/])"
    rf"|(?<!\w){_NUMBER_WORD}\s+(?:triệu|nghìn|ngàn|tỷ(?!\s+(?:lệ|số)))(?!\w)"
)


def states_money_amount(answer: str) -> bool:
    """Warning flag: the answer seems to name a concrete sum of money."""
    return _MONEY.search(unicodedata.normalize("NFC", answer).lower()) is not None
