"""Serve article text from the parsed law, for the citation panel."""

from fastapi import APIRouter

from app.config import Settings
from app.law.service import ArticleNotFoundError, LawService, load_articles
from contract.mock.state import ApiError, error_responses
from contract.models import Article

router = APIRouter()


@router.get("/api/laws/{law_id}/articles/{article_no}", responses=error_responses(404, 422))
async def article(law_id: str, article_no: int) -> Article:
    # The same settings as the real server, so that the mock also runs inside the image.
    settings = Settings()
    service = LawService(settings.law_id, load_articles(settings.articles_file))
    try:
        return service.article(law_id, article_no)
    except ArticleNotFoundError:
        raise ApiError(404, "not_found") from None
