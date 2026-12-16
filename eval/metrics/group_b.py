"""Code checks for Group B calculation answers (numeric tolerance and no-money warnings)."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from golden_grading import states_money_amount
from golden_models import Tolerance

Unit = Literal["dong", "ngay", "gio"]

_NUM = r"\d+(?:[.,]\d+)*"
_CURRENCY = r"(?:đồng|vnđ|vnd|đ)(?!\w)"
_DONG_RE = re.compile(
    rf"(?<![\w.,/])({_NUM})\s*(?:(tỷ(?!\s+(?:lệ|số))|triệu|nghìn|ngàn|tr(?!\w)|k(?!\w))"
    rf"(?:\s*{_CURRENCY})?|{_CURRENCY})"
)
_NGAY_RE = re.compile(rf"(?<![\w.,/])({_NUM})\s*ngày(?!\w)")
_GIO_RE = re.compile(rf"(?<![\w.,/])({_NUM})\s*(?:giờ|tiếng)(?!\w)")
_SCALE = {
    "tỷ": 1_000_000_000.0,
    "triệu": 1_000_000.0,
    "tr": 1_000_000.0,
    "nghìn": 1_000.0,
    "ngàn": 1_000.0,
    "k": 1_000.0,
}


@dataclass(frozen=True)
class GroupBCheck:
    question_id: str
    kind: Literal["numeric", "no_money_amount"]
    passed: bool
    expected_value: int | None = None
    unit: Unit | None = None
    matched_value: float | None = None
    extracted: tuple[float, ...] = ()


def _parse_number(raw: str) -> float | None:
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", raw):
        return float(raw.replace(".", ""))
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+", raw):
        return float(raw.replace(",", ""))
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+,\d+", raw):
        return float(raw.replace(".", "").replace(",", "."))
    normalized = raw.replace(",", ".")
    if normalized.count(".") > 1:
        return None
    try:
        return float(normalized)
    except ValueError:
        return None


def extract_values(text: str, unit: Unit) -> tuple[float, ...]:
    """Extract numeric amounts paired with `unit` from a Vietnamese answer."""
    cleaned = re.sub(r"[*_`]", "", unicodedata.normalize("NFC", text).lower())
    values: list[float] = []
    if unit == "dong":
        for match in _DONG_RE.finditer(cleaned):
            base = _parse_number(match.group(1))
            if base is None:
                continue
            scale = _SCALE.get(match.group(2) or "", 1.0)
            values.append(base * scale)
    else:
        pattern = _NGAY_RE if unit == "ngay" else _GIO_RE
        for match in pattern.finditer(cleaned):
            base = _parse_number(match.group(1))
            if base is not None:
                values.append(base)
    return tuple(dict.fromkeys(values))


def check_group_b(
    question_id: str,
    answer_text: str,
    answer_value: int | None,
    answer_unit: Unit | None,
    answer_tolerance: Tolerance | None,
    behavior_checks: Sequence[str] = (),
) -> GroupBCheck | None:
    """Compare a Group B answer against numeric `answer_value` or `no_money_amount` warning."""
    if answer_value is not None and answer_unit is not None and answer_tolerance is not None:
        extracted = extract_values(answer_text, answer_unit)
        matched = next(
            (val for val in extracted if answer_tolerance.accepts(answer_value, val)),
            None,
        )
        return GroupBCheck(
            question_id=question_id,
            kind="numeric",
            passed=matched is not None,
            expected_value=answer_value,
            unit=answer_unit,
            matched_value=matched,
            extracted=extracted,
        )
    if "no_money_amount" in behavior_checks:
        return GroupBCheck(
            question_id=question_id,
            kind="no_money_amount",
            passed=not states_money_amount(answer_text),
        )
    return None
