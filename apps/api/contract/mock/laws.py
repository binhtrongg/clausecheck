"""Serve article text from the parsed law, for the citation panel."""

from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel

from contract.mock.state import ApiError, error_responses
from contract.models import Article, Clause

LAW_ID = "lao-dong-2019"
ARTICLES_FILE = Path(__file__).resolve().parents[4] / "data/laws/parsed/articles.jsonl"

router = APIRouter()


class _ParsedArticle(BaseModel):
    article_no: int
    article_title: str
    chapter: str
    section: str | None
    text: str
    clauses: list[Clause]


@router.get("/api/laws/{law_id}/articles/{article_no}", responses=error_responses(404, 422))
async def article(law_id: str, article_no: int) -> Article:
    if law_id == LAW_ID:
        for line in ARTICLES_FILE.read_text(encoding="utf-8").splitlines():
            parsed = _ParsedArticle.model_validate_json(line)
            if parsed.article_no == article_no:
                return Article(
                    law_id=law_id,
                    article_no=article_no,
                    title=parsed.article_title,
                    chapter=parsed.chapter,
                    section=parsed.section,
                    text=parsed.text,
                    clauses=parsed.clauses,
                )
    raise ApiError(404, "not_found")
