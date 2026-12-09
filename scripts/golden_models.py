"""Typed readers for the golden set and the parsed law (shared by the golden scripts)."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ROOT = Path(__file__).resolve().parent.parent
GOLDEN_DIR = ROOT / "eval/golden"
ARTICLES_FILE = ROOT / "data/laws/parsed/articles.jsonl"
PENDING_FILE = ROOT / "data/laws/notes/pending_amendments.json"

Behavior = Literal[
    "answer",
    "partial_answer",
    "refuse_out_of_scope",
    "clarify",
    "warn_pending_change",
    "out_of_corpus",
    "refuse_unlawful",
]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ArticleRef(Strict):
    article: int
    clause: int | str | None = None


class Evidence(ArticleRef):
    point: str | None = None
    text: str


class Tolerance(Strict):
    type: Literal["abs", "rel"]
    value: float = Field(ge=0)

    def accepts(self, expected: int, actual: float) -> bool:
        """Grade a numeric answer in code; 'rel' is a fraction of the expected value."""
        limit = self.value if self.type == "abs" else self.value * abs(expected)
        return abs(actual - expected) <= limit


class KeyPoint(Strict):
    text: str
    required: bool


class Label(Strict):
    id: str
    expected_behavior: Behavior
    expected_articles: list[ArticleRef]
    key_points: list[KeyPoint]
    must_not_say: list[str]
    evidence: list[Evidence]
    answer_value: int | None
    answer_unit: Literal["dong", "ngay", "gio"] | None
    answer_tolerance: Tolerance | None
    calc_ref: str | None
    pending_ref: str | None
    confidence: Literal["high", "medium", "low"]
    reviewer_notes: str
    verified: bool
    verified_by: str | None = None
    verified_at: date | None = None
    verified_note: str | None = None
    review_status: Literal["ai_checked"] | None = None
    interpretive: bool
    # Set when the answer holds only for the texts the corpus has today.
    corpus_scope: str | None = None
    behavior_checks: list[Literal["no_money_amount"]] = []


class Question(BaseModel):
    id: str
    group: Literal["A", "B", "C", "D", "E"]
    status: Literal["keep", "dropped"]
    question: str
    split: str = ""
    needs_document: bool = False
    attachments: list[str] = []
    messy: bool = False
    mixed: bool = False
    adjacent: bool = False

    @property
    def awaits_document(self) -> bool:
        """Group C cannot be labelled until a document is attached."""
        return self.group == "C" and not self.attachments


class SelectedQuestion(BaseModel):
    id: str


class Selection(BaseModel):
    selected: list[SelectedQuestion]


class SplitOverrides(Strict):
    """Hand-made decisions that take precedence over the hash assignment."""

    clusters: list[list[str]] = []
    # Groups whose planned test set is exactly the listed ids.
    test_groups: dict[Literal["A", "B", "C", "D", "E"], list[str]] = {}
    test: list[str] = []
    dev: list[str] = []


class Point(BaseModel):
    letter: str
    text: str


class Clause(BaseModel):
    clause_no: str
    text: str
    points: list[Point]


class Article(BaseModel):
    article_no: int
    text: str
    clauses: list[Clause]


class AffectedArticle(BaseModel):
    article_no: int
    verified: bool


class PendingLaw(BaseModel):
    id: str
    affected_articles: list[AffectedArticle] = []


class PendingFile(BaseModel):
    pending: list[PendingLaw]


def read_jsonl[Model: BaseModel](path: Path, model: type[Model]) -> list[Model]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [model.model_validate_json(line) for line in lines if line.strip()]
