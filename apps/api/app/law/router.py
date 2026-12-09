"""GET /api/laws/{law_id}/articles/{article_no}: open to everyone, guests included."""

from fastapi import APIRouter

from app.law.service import LawService
from contract.models import Article


def law_router(service: LawService) -> APIRouter:
    router = APIRouter()

    @router.get("/api/laws/{law_id}/articles/{article_no}")
    async def article(law_id: str, article_no: int) -> Article:
        return service.article(law_id, article_no)

    return router
