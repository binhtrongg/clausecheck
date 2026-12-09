"""Article text from the parsed law, for the citation panel. No model and no index involved."""

from collections.abc import Mapping
from pathlib import Path

from pydantic import BaseModel

from contract.models import Article, Clause


class ArticleNotFoundError(Exception):
    """The law or the article is not there."""


class ParsedArticle(BaseModel):
    """One line of the parsed articles file."""

    article_no: int
    article_title: str
    chapter: str
    section: str | None
    text: str
    clauses: list[Clause]


def load_articles(path: Path) -> dict[int, ParsedArticle]:
    articles: dict[int, ParsedArticle] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            parsed = ParsedArticle.model_validate_json(line)
            articles[parsed.article_no] = parsed
    return articles


class LawService:
    def __init__(self, law_id: str, articles: Mapping[int, ParsedArticle]) -> None:
        self._law_id = law_id
        self._articles = articles

    def article(self, law_id: str, article_no: int) -> Article:
        parsed = self._articles.get(article_no) if law_id == self._law_id else None
        if parsed is None:
            raise ArticleNotFoundError
        return Article(
            law_id=law_id,
            article_no=article_no,
            title=parsed.article_title,
            chapter=parsed.chapter,
            section=parsed.section,
            text=parsed.text,
            clauses=parsed.clauses,
        )
