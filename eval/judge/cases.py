"""Build judge cases from a saved answer run and the labels of dev questions."""

import re
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel

from eval.runners.report import QuestionResult, Report
from ports.judge import Behavior, CitedArticle, JudgeCase, RubricPoint

ROOT = Path(__file__).resolve().parents[2]
GOLDEN_DIR = ROOT / "eval/golden"
ARTICLES_FILE = ROOT / "data/laws/parsed/articles.jsonl"
_CITED_NUMBER = re.compile(r"Điều (\d+)")


class _QuestionRow(BaseModel):
    id: str
    split: str = ""
    question: str = ""
    attachments: list[str] = []


class _KeyPoint(BaseModel):
    text: str
    required: bool


class _LabelRow(BaseModel):
    id: str


class _Label(BaseModel):
    expected_behavior: Behavior
    key_points: list[_KeyPoint]
    must_not_say: list[str]


class _Point(BaseModel):
    letter: str
    text: str


class _Clause(BaseModel):
    clause_no: str
    text: str
    points: list[_Point]


class _Article(BaseModel):
    article_no: int
    article_title: str
    text: str
    clauses: list[_Clause]

    def render(self) -> str:
        lines = [f"Điều {self.article_no}. {self.article_title}", self.text]
        for clause in self.clauses:
            lines.append(f"{clause.clause_no}. {clause.text}")
            lines += [f"{point.letter}) {point.text}" for point in clause.points]
        return "\n".join(line for line in lines if line)


def _lines(path: Path) -> list[str]:
    return [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


class CaseSource:
    """Dev questions only, unless the frozen test run asks for its split; others are an error."""

    def __init__(
        self, report_file: Path, golden_dir: Path = GOLDEN_DIR, split: str = "dev"
    ) -> None:
        self.report = Report.model_validate_json(report_file.read_text(encoding="utf-8"))
        self.results = {r.id: r for r in self.report.results}
        rows = [_QuestionRow.model_validate_json(x) for x in _lines(golden_dir / "questions.jsonl")]
        self.questions = {row.id: row for row in rows if row.split == split}
        self._labels = {
            label_id: _Label.model_validate_json(line)
            for line in _lines(golden_dir / "labels.jsonl")
            if (label_id := _LabelRow.model_validate_json(line).id) in self.questions
        }
        articles = [_Article.model_validate_json(x) for x in _lines(ARTICLES_FILE)]
        self._articles = {a.article_no: a.render() for a in articles}

    def result(self, question_id: str) -> QuestionResult:
        if question_id not in self.questions:
            raise ValueError(f"{question_id} is not in the split of this report")
        return self.results[question_id]

    def _cited(self, citations: Sequence[str], ungrounded: Sequence[int]) -> list[CitedArticle]:
        grounded = [int(m[1]) for c in citations if (m := _CITED_NUMBER.search(c))]
        numbers = dict.fromkeys([*grounded, *ungrounded])
        return [
            CitedArticle(no, no not in ungrounded, self._articles.get(no, "(không có điều này)"))
            for no in numbers
        ]

    def case(self, question_id: str) -> JudgeCase:
        result = self.result(question_id)
        if result.answer is None:
            raise ValueError(f"{question_id} has no answer in the report")
        label = self._labels[question_id]
        return JudgeCase(
            question=self.questions[question_id].question,
            expected_behavior=label.expected_behavior,
            key_points=[RubricPoint(p.text, p.required) for p in label.key_points],
            must_not_say=label.must_not_say,
            answer=result.answer.text,
            citations=result.answer.citations,
            cited_articles=self._cited(result.answer.citations, result.answer.ungrounded),
        )
