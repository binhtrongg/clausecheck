"""Whether a question looks like it asks for a calculation.

The planner decides which calculator to call. This only says whether it is worth one more call
once the planner can no longer search: the rule of the planner prompt, "figures stated and an
amount or a number of days asked", read from the user's words. It leans towards yes, since a
wrong yes costs one small call and a wrong no loses the calculation.
"""

import re
import unicodedata
from collections.abc import Iterable, Sequence

_NUMBER = r"(?:\d+(?:[.,]\d+)*|một|hai|ba|bốn|năm|sáu|bảy|tám|chín|mười|nửa)"
_UNIT = r"(?:triệu|tr|củ|nghìn|ngàn|k|đồng|đ|vnđ|vnd|năm|tháng|tuần|ngày|giờ|tiếng|h)"
# "8 tháng", "10tr", "ba năm", or a long sum written with separators.
_FIGURE = re.compile(rf"\b{_NUMBER}\s*{_UNIT}\b|\b\d{{1,3}}(?:[.,]\d{{3}}){{2,}}")
# Words that ask for a quantity. "lương", "tiền" or "bồi thường" alone also open many yes-or-no
# questions, so they are not enough.
_ASKED = re.compile(
    r"bao nhiêu|bao nhiu|\bmấy\b|\btính\b|trợ cấp|(?:được|hưởng|nhận)\s+(?:những\s+)?gì"
)


def _said(texts: Iterable[str]) -> str:
    return unicodedata.normalize("NFC", " ".join(texts)).lower()


def needs_calculation(question: str, earlier: Sequence[str] = ()) -> bool:
    """`earlier` are the user's messages before this one. A follow-up may take its figures from
    them, and may only change a figure of what they asked."""
    now, before = _said((question,)), _said(earlier)
    figure_now = bool(_FIGURE.search(now))
    asked = bool(_ASKED.search(now)) or (figure_now and bool(_ASKED.search(before)))
    return asked and (figure_now or bool(_FIGURE.search(before)))
