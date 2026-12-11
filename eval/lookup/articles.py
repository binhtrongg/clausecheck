"""The parsed articles, and which of them can be asked about."""

import re
from pathlib import Path

from pydantic import BaseModel

REPO = Path(__file__).resolve().parents[2]
ARTICLES_FILE = REPO / "data/laws/parsed/articles.jsonl"
LOOKUP_DIR = REPO / "eval/lookup"

# One sentence that only hands the matter to someone else leaves nothing to ask about.
_DELEGATION_ONLY = re.compile(r"(?:Chính phủ|Bộ trưởng[^.]*?) quy định[^.]*\.?")


class Point(BaseModel):
    text: str


class Clause(BaseModel):
    clause_no: str
    text: str
    points: list[Point] = []


class Article(BaseModel):
    article_no: int
    article_title: str
    text: str
    clauses: list[Clause]

    @property
    def body(self) -> str:
        """Everything the article says, one line per clause or point."""
        lines = [self.text]
        for clause in self.clauses:
            lines.append(clause.text)
            lines += [point.text for point in clause.points]
        return "\n".join(line for line in lines if line)


def load_articles(path: Path = ARTICLES_FILE) -> list[Article]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [Article.model_validate_json(line) for line in lines if line.strip()]


def is_substantive(article: Article) -> bool:
    return not _DELEGATION_ONLY.fullmatch(article.body.strip())
