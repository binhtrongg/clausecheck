"""What a calculator returns, and the Vietnamese text the answer step reads."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from math import floor

from agent.calc.assumptions import Assumption

RESULT_HEADER = "Kết quả tính (do công cụ tính, dùng đúng các số này, không tự tính lại)"
NOTES_HEADER = "Lưu ý"
ASSUMPTIONS_HEADER = "Giả định (assumptions)"
CENTS = Decimal("0.01")


def round_half_up(value: Fraction) -> int:
    """Whole units, halves rounded up. Amounts here are never negative."""
    return floor(value + Fraction(1, 2))


def format_vnd(amount: int) -> str:
    return f"{amount:,}".replace(",", ".") + " đồng"


def format_number(value: Fraction) -> str:
    """At most two decimals, no trailing zeros, comma as the Vietnamese decimal mark."""
    rounded = (Decimal(value.numerator) / Decimal(value.denominator)).quantize(
        CENTS, rounding=ROUND_HALF_UP
    )
    return f"{rounded:f}".rstrip("0").rstrip(".").replace(".", ",")


@dataclass(frozen=True)
class CalcResult:
    # The steps, one per line, each with the article that fixes the rule.
    steps: tuple[str, ...]
    conclusion: str
    # Articles of the corpus that the answer may cite for this result.
    articles: tuple[int, ...]
    notes: tuple[str, ...] = ()
    # Filled only by the calculators of `calc_assumptions`.
    assumptions: tuple[Assumption, ...] = ()

    def render(self) -> str:
        parts = [RESULT_HEADER, *self.steps, f"Kết luận: {self.conclusion}"]
        if self.notes:
            parts += [f"{NOTES_HEADER}:", *(f"- {note}" for note in self.notes)]
        if self.assumptions:
            parts += [f"{ASSUMPTIONS_HEADER}:", *(a.line() for a in self.assumptions)]
        return "\n".join(parts)
