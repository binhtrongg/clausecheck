"""FastAPI entry point. Run with: uv run uvicorn app.main:app"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.chat.router import chat_router
from app.composition import api_caps, build_auth, build_container, chat_service
from app.config import Settings
from app.http.errors import register_error_handlers
from app.http.logging import configure_logging
from app.http.origin import OriginMiddleware
from app.http.request_context import RequestContextMiddleware


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    if settings.log_json:
        configure_logging()
    container = build_container(settings, api_caps(settings))

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await container.repositories.close()

    app = FastAPI(title="Labour law assistant API", version="0.1.0", lifespan=lifespan)
    app.state.container = container
    stores = (container.repositories.users, container.repositories.quota)
    auth = build_auth(settings, container.clock, container.identity, stores)
    app.include_router(auth.router)
    app.include_router(chat_router(chat_service(container)))
    register_error_handlers(app)
    # The last one added is the outermost: ids and logs cover refused requests too.
    app.add_middleware(OriginMiddleware, allowed_origins=settings.allowed_origins)
    app.add_middleware(RequestContextMiddleware)

    @app.get("/health")
    async def health() -> dict[str, str]:
        # Dependency checks (Qdrant, Postgres, LLM) are added with their adapters.
        return {"status": "ok"}

    return app


app = create_app()
