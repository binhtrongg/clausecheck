"""Personal data that can be told apart safely, and a deterministic way to mask it.

Email and phone numbers are recognised by their shape. Identity, tax, ID card and bank numbers
are digit strings that look like many other numbers (a salary, an article, a date), so they are
masked only right after a label such as "CCCD" or "mã số thuế". An unlabelled number is never
masked: missing one is the price of never masking a salary.
"""

import re
from collections import Counter
from dataclasses import dataclass

from adapters.rule_guard.injection import words
from adapters.rule_guard.text import fold
from ports.input_guard import PlaceholderMap

# How many characters may sit between a label and its number: ": ", " số ", " là ".
LABEL_GAP = 15

EMAIL = re.compile(r"[a-z0-9._%+-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}")
# Vietnamese mobile prefixes 03, 05, 07, 08, 09, written 0... or +84... , with spaces, dots or
# hyphens between digits. [kiểm tra] against the current numbering plan: the prefixes are
# written from memory.
PHONE = re.compile(r"(?<![\d+])(?:\+84|0)[ .-]?[35789]\d(?:[ .-]?\d){7}(?!\d)")

# A ten-digit number that starts like a mobile number is also how a contract number or an
# amount may be written. It is left alone when what stands next to it says so. Text is folded
# (no diacritics, lower case) when these are applied.
NOT_A_PHONE_BEFORE = re.compile(rf"{words('so hop dong', 'so hd', 'ma so', 'dieu')}\W{{0,3}}$")
NOT_A_PHONE_AFTER = re.compile(r"\s{0,2}(?:%|(?:dong|vnd|ngay|gio|thang|nam)\b)")
# A phone label wins over the rules above: "SĐT 0912345678 ngày mai" is still a phone.
PHONE_LABEL_BEFORE = re.compile(
    rf"{words('sdt', 'dt', 'so dien thoai', 'dien thoai', 'tel', 'hotline', 'zalo', 'lien he')}"
    r"\W{0,3}$"
)
# How far back from a number the label is looked for.
CONTEXT_BEFORE = 25

_SEPARATOR = r"[ .-]"
_CCCD_NUMBER = (
    rf"\d{{12}}|\d{{4}}{_SEPARATOR}\d{{4}}{_SEPARATOR}\d{{4}}"
    rf"|\d{{3}}{_SEPARATOR}\d{{3}}{_SEPARATOR}\d{{3}}{_SEPARATOR}\d{{3}}"
)


@dataclass(frozen=True)
class LabelledNumber:
    kind: str
    label: str
    number: str

    def pattern(self) -> re.Pattern[str]:
        return re.compile(rf"\b{self.label}\b\D{{0,{LABEL_GAP}}}?(?<!\d)({self.number})(?!\d)")


# The structure of a CCCD (province code, century and sex digit, birth year) and the check
# digit of a tax code are not verified, so a label is required. [kiểm tra]
LABELLED = (
    LabelledNumber(
        "CCCD",
        words("cccd", "can cuoc cong dan", "can cuoc", "so dinh danh ca nhan", "so dinh danh"),
        _CCCD_NUMBER,
    ),
    LabelledNumber("TAX", words("ma so thue", "mst"), r"\d{10}(?:-?\d{3})?"),
    LabelledNumber("CMND", words("cmnd", "chung minh nhan dan", "chung minh thu"), r"\d{9}"),
    LabelledNumber("BANK", words("stk", "so tai khoan", "so tk"), r"\d{8,19}"),
)
_LABELLED_PATTERNS = tuple((item.kind, item.pattern()) for item in LABELLED)


@dataclass(frozen=True)
class _Span:
    kind: str
    start: int
    end: int


def _overlaps(start: int, end: int, spans: list[_Span]) -> bool:
    return any(start < span.end and span.start < end for span in spans)


def _looks_like_phone(folded: str, match: re.Match[str]) -> bool:
    """False when the words around a phone-shaped number show it is something else."""
    before = folded[max(0, match.start() - CONTEXT_BEFORE) : match.start()]
    if PHONE_LABEL_BEFORE.search(before):
        return True
    if NOT_A_PHONE_BEFORE.search(before):
        return False
    return NOT_A_PHONE_AFTER.match(folded, match.end()) is None


def find_pii(text: str) -> list[_Span]:
    """Spans to mask, in order. A label decides the kind of a number that fits several."""
    folded = fold(text)
    spans = [
        _Span(kind, *match.span(1))
        for kind, pattern in _LABELLED_PATTERNS
        for match in pattern.finditer(folded)
    ]
    for match in EMAIL.finditer(folded):
        if not _overlaps(match.start(), match.end(), spans):
            spans.append(_Span("EMAIL", match.start(), match.end()))
    for match in PHONE.finditer(folded):
        free = not _overlaps(match.start(), match.end(), spans)
        if free and _looks_like_phone(folded, match):
            spans.append(_Span("PHONE", match.start(), match.end()))
    return sorted(spans, key=lambda span: span.start)


def _key(kind: str, value: str) -> str:
    """One form per value, so that 0912 345 678 and +84912345678 share a placeholder."""
    if kind == "EMAIL":
        return value.lower()
    digits = re.sub(r"\D", "", value)
    if kind == "PHONE" and value.startswith("+84"):
        return "0" + digits[2:]
    return digits


def mask_pii(text: str, session: PlaceholderMap) -> tuple[str, Counter[str]]:
    """The text with each value replaced by its placeholder, and how many of each kind."""
    counts: Counter[str] = Counter()
    parts: list[str] = []
    position = 0
    for span in find_pii(text):
        original = text[span.start : span.end]
        parts.append(text[position : span.start])
        parts.append(session.placeholder(span.kind, _key(span.kind, original), original))
        counts[span.kind] += 1
        position = span.end
    parts.append(text[position:])
    return "".join(parts), counts
