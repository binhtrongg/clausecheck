"""FastAPI entry point. Run with: uv run uvicorn app.main:app"""

from fastapi import FastAPI

from app.chat import chat_router
from app.composition import api_caps, build_container
from app.config import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    app = FastAPI(title="Labour law assistant API", version="0.1.0")
    container = build_container(settings, api_caps(settings))
    app.state.container = container
    app.include_router(chat_router(container))

    @app.get("/health")
    async def health() -> dict[str, str]:
        # Dependency checks (Qdrant, Postgres, LLM) are added with their adapters.
        return {"status": "ok"}

    return app


app = create_app()
