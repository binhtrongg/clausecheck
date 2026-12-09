"""Serve article text from the parsed law, for the citation panel."""

from fastapi import APIRouter
from pydantic import BaseModel

from app.config import Settings
from contract.mock.state import ApiError, error_responses
from contract.models import Article, Clause

LAW_ID = "lao-dong-2019"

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
        # The same setting as the real server, so that the mock also runs inside the image.
        articles_file = Settings().articles_file
        for line in articles_file.read_text(encoding="utf-8").splitlines():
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
