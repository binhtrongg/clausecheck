"""One grade of one answer, whether given by the owner or by the judge."""

from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict

from ports.judge import Coverage

Overall = Literal["pass", "fail"]


class PointGrade(BaseModel):
    model_config = ConfigDict(extra="forbid")
    index: int
    required: bool
    text: str
    verdict: Coverage | None


class HumanGrade(BaseModel):
    """A template row has None everywhere; every field must be filled before comparing."""

    model_config = ConfigDict(extra="forbid")
    question_id: str
    behavior_ok: bool | None
    key_points: list[PointGrade]
    must_not_say_violations: list[int] | None
    citations_ok: bool | None
    overall: Overall | None
    note: str = ""

    def unfilled(self) -> list[str]:
        values = {
            "behavior_ok": self.behavior_ok,
            "must_not_say_violations": self.must_not_say_violations,
            "citations_ok": self.citations_ok,
            "overall": self.overall,
            **{f"key_points[{p.index}]": p.verdict for p in self.key_points},
        }
        return [name for name, value in values.items() if value is None]


POINT_VALUE: dict[Coverage, float] = {"covered": 1.0, "partial": 0.5, "missing": 0.0}


def soft_score(points: Sequence[tuple[bool, Coverage]]) -> float | None:
    """Mean over the required points; None when there is none."""
    values = [POINT_VALUE[verdict] for required, verdict in points if required]
    return sum(values) / len(values) if values else None


def overall_of(
    behavior_ok: bool,
    points: Sequence[tuple[bool, Coverage]],
    violations: Sequence[int],
) -> Overall:
    """The fixed rule (see rubric.OVERALL_RULE). `points` are (required, verdict)."""
    required_met = all(verdict != "missing" for required, verdict in points if required)
    return "pass" if behavior_ok and required_met and not violations else "fail"
