"""Load the dev questions. Test-split rows are dropped before anything is parsed further, and
only `load_frozen_test` (used by the one frozen test run) reads them."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel


class _Row(BaseModel):
    id: str
    split: str = ""
    status: str = ""


class _Question(BaseModel):
    id: str
    group: Literal["A", "B", "C", "D", "E"]
    question: str
    attachments: list[str] = []


class _ArticleRef(BaseModel):
    article: int


class _Label(BaseModel):
    expected_articles: list[_ArticleRef]
    verified: bool


class _LabelId(BaseModel):
    id: str


class _Role(BaseModel):
    question_id: str
    article: int
    role: Literal["core", "supporting"]
    reviewed: bool


class DevQuestion(BaseModel):
    id: str
    group: Literal["A", "B", "C", "D", "E"]
    question: str
    has_attachment: bool
    # Paths inside the golden folder, as written in questions.jsonl.
    attachments: list[str]
    expected: list[int]
    label_verified: bool
    # Expected articles whose role is core, and whether the owner reviewed the roles.
    core: list[int]
    roles_reviewed: bool


def _lines(path: Path) -> list[str]:
    return [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _load_roles(golden_dir: Path) -> dict[str, list[_Role]]:
    roles: dict[str, list[_Role]] = {}
    for line in _lines(golden_dir / "article_roles_dev.jsonl"):
        role = _Role.model_validate_json(line)
        roles.setdefault(role.question_id, []).append(role)
    return roles


def _dev_question(
    question: _Question, label: _Label, roles: list[_Role], split: str
) -> DevQuestion:
    expected = sorted({ref.article for ref in label.expected_articles})
    if split == "dev" and sorted(role.article for role in roles) != expected:
        raise ValueError(f"{question.id}: article roles do not match the label")
    return DevQuestion(
        id=question.id,
        group=question.group,
        question=question.question,
        has_attachment=bool(question.attachments),
        attachments=question.attachments,
        expected=expected,
        label_verified=label.verified,
        core=sorted(role.article for role in roles if role.role == "core"),
        roles_reviewed=bool(roles) and all(role.reviewed for role in roles),
    )


def load_dev(golden_dir: Path) -> list[DevQuestion]:
    return _load(golden_dir, "dev")


def load_frozen_test(golden_dir: Path, split: str = "test") -> list[DevQuestion]:
    """The frozen test questions. Roles exist for dev only, so `core` is empty here."""
    return _load(golden_dir, split)


def _load(golden_dir: Path, split: str) -> list[DevQuestion]:
    questions: list[_Question] = []
    for line in _lines(golden_dir / "questions.jsonl"):
        row = _Row.model_validate_json(line)
        if row.split == split and row.status == "keep":
            questions.append(_Question.model_validate_json(line))
    wanted = {q.id for q in questions}
    labels: dict[str, _Label] = {}
    for line in _lines(golden_dir / "labels.jsonl"):
        label_id = _LabelId.model_validate_json(line).id
        if label_id in wanted:
            labels[label_id] = _Label.model_validate_json(line)
    if missing := wanted - labels.keys():
        raise ValueError(f"dev questions without a label: {sorted(missing)}")
    roles = _load_roles(golden_dir) if split == "dev" else {}
    return [_dev_question(q, labels[q.id], roles.get(q.id, []), split) for q in questions]
