"""Check eval/golden/article_roles_dev.jsonl: which labelled articles are core, dev only."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Literal

from golden_models import Label, Question, Strict, read_jsonl

ROLES_FILE_NAME = "article_roles_dev.jsonl"


class ArticleRole(Strict):
    question_id: str
    article: int
    role: Literal["core", "supporting"]
    reason: str
    reviewed: bool


def check_roles(
    roles: list[ArticleRole], questions: dict[str, Question], labels: list[Label]
) -> list[str]:
    """Rows must be dev questions and their labelled articles, each exactly once."""
    dev = {q.id for q in questions.values() if q.status == "keep" and q.split == "dev"}
    wanted = {
        (label.id, ref.article)
        for label in labels
        if label.id in dev
        for ref in label.expected_articles
    }
    seen = Counter((row.question_id, row.article) for row in roles)
    failures = [f"{q}: article {a} has several roles" for (q, a), n in seen.items() if n > 1]
    for question_id, article in seen.keys() - wanted:
        problem = "is not a dev question" if question_id not in dev else "has no label for it"
        failures.append(f"{question_id}: role for article {article}, which {problem}")
    failures += [f"{q}: article {a} has no role" for q, a in wanted - seen.keys()]
    for question_id in {row.question_id for row in roles}:
        rows = [row for row in roles if row.question_id == question_id]
        if not any(row.role == "core" for row in rows):
            failures.append(f"{question_id}: no core article")
        if len({row.reviewed for row in rows}) > 1:
            failures.append(f"{question_id}: reviewed differs between its articles")
    return sorted(failures)


def check_roles_file(
    golden_dir: Path, questions: dict[str, Question], labels: list[Label]
) -> list[str]:
    path = golden_dir / ROLES_FILE_NAME
    if not path.is_file():
        return [f"{ROLES_FILE_NAME} is missing"]
    return check_roles(read_jsonl(path, ArticleRole), questions, labels)
