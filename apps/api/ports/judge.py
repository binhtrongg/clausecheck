"""Judge port: grades one answer against the rubric of its golden label."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

Behavior = Literal[
    "answer",
    "partial_answer",
    "refuse_out_of_scope",
    "clarify",
    "warn_pending_change",
    "out_of_corpus",
    "refuse_unlawful",
]
Coverage = Literal["covered", "partial", "missing"]


@dataclass(frozen=True)
class RubricPoint:
    text: str
    required: bool


@dataclass(frozen=True)
class CitedArticle:
    article_no: int
    in_context: bool
    text: str


@dataclass(frozen=True)
class JudgeCase:
    """Everything the judge may see. It never includes who generated the answer."""

    question: str
    expected_behavior: Behavior
    key_points: Sequence[RubricPoint]
    must_not_say: Sequence[str]
    answer: str
    citations: Sequence[str]
    cited_articles: Sequence[CitedArticle]


@dataclass(frozen=True)
class PointVerdict:
    index: int  # 1-based position in JudgeCase.key_points
    verdict: Coverage
    evidence: str
    # Set when no quote from the answer could be obtained; `verdict` is then "missing".
    evidence_invalid: bool = False
    rejected_evidence: str = ""


@dataclass(frozen=True)
class Violation:
    index: int  # 1-based position in JudgeCase.must_not_say
    reason: str


@dataclass(frozen=True)
class Judgement:
    behavior_ok: bool
    behavior_reason: str
    key_points: Sequence[PointVerdict]
    violations: Sequence[Violation]
    citations_ok: bool
    citations_reason: str


@dataclass(frozen=True)
class JudgeResult:
    judgement: Judgement
    model_id: str
    attempts: int
    evidence_retries: int
    input_tokens: int
    output_tokens: int
    cost_usd: float
    seconds: float


class Judge(Protocol):
    model_id: str

    async def judge(self, case: JudgeCase) -> JudgeResult: ...
