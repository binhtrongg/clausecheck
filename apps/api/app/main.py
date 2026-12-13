"""FastAPI entry point. Run with: uv run uvicorn app.main:app"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.auth.router import GUEST_COOKIE, SESSION_COOKIE
from app.chat.router import chat_router
from app.composition import (
    api_caps,
    app_secret,
    build_auth,
    build_container,
    build_quota,
    chat_service,
    consent_service,
    conversation_service,
    feedback_service,
    title_service,
    upload_service,
)
from app.composition.container import Container
from app.config import Settings
from app.consent.router import consent_router, consented
from app.conversation.cleanup import run_cleanup
from app.conversation.router import conversation_router
from app.feedback.router import feedback_router
from app.health.router import health_router
from app.health.service import HealthService
from app.http.client_address import ClientAddressMiddleware
from app.http.errors import register_error_handlers
from app.http.logging import configure_logging
from app.http.origin import OriginMiddleware
from app.http.rate_limit import RateLimitMiddleware, RateRule
from app.http.request_context import RequestContextMiddleware
from app.law.router import law_router
from app.law.service import LawService, load_articles
from app.upload.cleanup import run_cleanup as run_document_cleanup
from app.upload.router import upload_router


def _rate_rules(settings: Settings) -> tuple[RateRule, ...]:
    return (
        RateRule("/api/auth/", per_ip=settings.rate_limit_auth_per_ip),
        # Each acceptance stores a row, and a caller without a cookie is a new one every time.
        RateRule("/api/consent", per_ip=settings.rate_limit_auth_per_ip, methods=("POST",)),
        # Counted before the file is looked at, so a refused upload costs a request too.
        RateRule("/api/upload", per_ip=settings.rate_limit_upload_per_ip, methods=("POST",)),
        RateRule(
            "/api/chat",
            per_ip=settings.rate_limit_chat_per_ip,
            per_cookie=settings.rate_limit_chat_per_cookie,
            cookies=(SESSION_COOKIE, GUEST_COOKIE),
            methods=("POST",),
        ),
    )


async def _restore_daily_cost(container: Container) -> None:
    """Resume today's spending after a restart, so the daily cap cannot be dodged by one."""
    today = container.clock.now().date()
    total = await container.repositories.daily_cost.get(today)
    container.meter.restore_day(today, total.usd, total.neurons)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    if settings.log_json:
        configure_logging()
    container = build_container(settings, api_caps(settings), persist_ledger=False)

    conversations = conversation_service(container, settings)
    quota = build_quota(
        settings, container.clock, container.repositories.quota, app_secret(settings)
    )
    uploads = upload_service(container, quota, settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        await _restore_daily_cost(container)
        # A run that was in progress when the last process stopped can never finish.
        await conversations.release_all()
        # Reads that were running when the last process stopped never finish.
        await uploads.fail_pending()
        cleanups = [
            asyncio.create_task(
                run_cleanup(conversations, settings.conversation_cleanup_interval_s)
            ),
            asyncio.create_task(
                run_document_cleanup(uploads, settings.document_cleanup_interval_s)
            ),
        ]
        yield
        for cleanup in cleanups:
            cleanup.cancel()
        await asyncio.gather(*cleanups, return_exceptions=True)
        await uploads.wait_idle()
        await container.repositories.close()

    app = FastAPI(title="Labour law assistant API", version="0.1.0", lifespan=lifespan)
    app.state.container = container
    secret = app_secret(settings)
    consent = consent_service(container, settings)
    parts = (container.repositories.users, quota, consent, secret)
    auth = build_auth(settings, container.clock, container.identity, parts)
    app.include_router(auth.router)
    app.include_router(consent_router(consent, auth.current_subject))
    with_consent = consented(consent, auth.current_subject)
    titler = title_service(container, conversations, settings)
    chat = chat_service(
        container,
        quota,
        conversations,
        settings.run_max_seconds,
        uploads,
        titler,
        settings.title_temp_chars,
    )
    app.include_router(chat_router(chat, with_consent))
    subjects = (auth.current_subject, with_consent)
    app.include_router(upload_router(uploads, subjects, settings.upload_max_bytes))
    app.include_router(conversation_router(conversations, auth.current_subject))
    app.include_router(feedback_router(feedback_service(container), auth.current_subject))
    health = HealthService(container.readiness, settings.ready_timeout_s)
    app.include_router(health_router(health))
    law = LawService(settings.law_id, load_articles(settings.articles_file))
    app.include_router(law_router(law))
    register_error_handlers(app)
    # The last one added is the outermost, so ids and logs cover refused requests too.
    app.add_middleware(RateLimitMiddleware, rules=_rate_rules(settings))
    app.add_middleware(OriginMiddleware, allowed_origins=settings.allowed_origins)
    app.add_middleware(RequestContextMiddleware)
    # Outermost: the rate limits and the quota below it see the caller's real address.
    app.add_middleware(
        ClientAddressMiddleware,
        networks=settings.trusted_networks,
        trusted_proxy=settings.trusted_proxy,
    )

    return app


app = create_app()
