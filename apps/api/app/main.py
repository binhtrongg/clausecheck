"""FastAPI entry point. Run with: uv run uvicorn app.main:app"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.chat.router import chat_router
from app.composition import api_caps, build_container, chat_service
from app.config import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    container = build_container(settings, api_caps(settings))

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await container.repositories.close()

    app = FastAPI(title="Labour law assistant API", version="0.1.0", lifespan=lifespan)
    app.state.container = container
    app.include_router(chat_router(chat_service(container)))

    @app.get("/health")
    async def health() -> dict[str, str]:
        # Dependency checks (Qdrant, Postgres, LLM) are added with their adapters.
        return {"status": "ok"}

    return app


app = create_app()
