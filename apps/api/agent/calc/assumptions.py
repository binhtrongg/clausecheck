"""What a calculation took for granted, and whether the user said it.

The user's words are read narrowly: when in doubt a value counts as not stated, so that the
answer names it as an assumption rather than as the user's own figure.
"""

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum


class Source(StrEnum):
    USER = "người dùng"
    DEFAULT = "mặc định"
    MODEL = "model đặt"


@dataclass(frozen=True)
class Assumption:
    name: str
    value: str
    reason: str
    source: Source

    def line(self) -> str:
        return f"- {self.name} = {self.value} (nguồn: {self.source.value}; {self.reason})"


_NUMBER = r"(\d+(?:[.,]\d+)?)"
_HOUR = r"(?:giờ|tiếng|h)\b"
_NOT = r"(?:chưa|không)\b[^.;?!]{0,30}?"
_MONEY = re.compile(r"(\d+(?:[.,]\d+)*)\s*(triệu|tr\b|nghìn|ngàn|k\b|đồng|đ\b|vnđ|vnd)?")
_SCALE = {"triệu": 1_000_000, "tr": 1_000_000, "nghìn": 1000, "ngàn": 1000, "k": 1000}


def said(texts: Sequence[str]) -> str:
    return unicodedata.normalize("NFC", " . ".join(texts)).lower()


def _numbers(pattern: str, text: str) -> list[Decimal]:
    return [Decimal(found.replace(",", ".")) for found in re.findall(pattern, text)]


def states_working_hours(text: str, hours: Decimal) -> bool:
    """ "208 giờ", or "26 ngày" together with "8 giờ một ngày"."""
    if hours in _numbers(rf"{_NUMBER}\s*{_HOUR}", text):
        return True
    daily = _numbers(rf"{_NUMBER}\s*{_HOUR}\s*(?:/|một|mỗi)\s*ngày", text)
    days = _numbers(rf"{_NUMBER}\s*ngày", text)
    return any(day * hour == hours for day in days for hour in daily)


def states_night_hours(text: str, hours: Decimal) -> bool:
    if hours == 0:
        return re.search(rf"{_NOT}đêm", text) is not None
    return "đêm" in text and hours in _numbers(rf"{_NUMBER}\s*{_HOUR}", text)


def _months_said(text: str) -> list[Decimal]:
    years = [number * 12 for number in _numbers(rf"{_NUMBER}\s*năm", text)]
    return [*_numbers(rf"{_NUMBER}\s*tháng", text), *years]


def states_insurance_months(text: str, months: int) -> bool:
    clauses = [part for part in re.split(r"[.,;?!]", text) if "thất nghiệp" in part]
    if months == 0:
        return any(re.search(_NOT, part) for part in clauses)
    return any(Decimal(months) in _months_said(part) for part in clauses)


def states_paid_months(text: str, months: int) -> bool:
    paid = r"(?:trả|nhận|chi trả)[^.;?!]{0,20}trợ cấp"
    clauses = [part for part in re.split(r"[.,;?!]", text) if re.search(paid, part)]
    if months == 0:
        return any(re.search(_NOT, part) for part in clauses)
    return any(Decimal(months) in _months_said(part) for part in clauses)


def states_days_taken(text: str, days: Decimal) -> bool:
    if days == 0:
        return re.search(r"chưa (?:nghỉ|dùng)", text) is not None
    return days in _numbers(rf"đã (?:nghỉ|dùng)\D{{0,15}}?{_NUMBER}\s*ngày", text)


def states_exact_rounding(text: str) -> bool:
    return re.search(r"đúng (?:theo )?tỷ lệ|không làm tròn", text) is not None


def states_amount(text: str, amount: int) -> bool:
    """An amount of money written in any usual way: "50.000", "50k", "50 nghìn"."""
    for number, unit in _MONEY.findall(text):
        grouped = re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", number)
        plain = number.replace(".", "").replace(",", "") if grouped else number.replace(",", ".")
        if plain.count(".") <= 1 and Decimal(plain) * _SCALE.get(unit, 1) == amount:
            return True
    return False


def source_of(*, filled: bool, stated: bool, is_default: bool) -> Source:
    """`filled` is whether the model wrote the value itself."""
    if filled and stated:
        return Source.USER
    return Source.DEFAULT if is_default else Source.MODEL
