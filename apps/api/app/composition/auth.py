"""Sign-in: the identity provider and the signed-token service."""

import secrets
from datetime import timedelta

from adapters.fakes.identity import FakeIdentityProvider
from adapters.providers.google import GoogleApp, GoogleEndpoints, GoogleIdentityProvider
from app.auth.router import AuthModule, CookieConfig, build_auth_module
from app.auth.service import AuthDependencies, AuthService, AuthTimes, QuotaLimits
from app.auth.tokens import Tokens
from app.config import Settings
from ports.clock import Clock
from ports.identity_provider import IdentityProvider
from ports.quota_repository import QuotaRepository
from ports.user_repository import UserRepository

RANDOM_SECRET_BYTES = 48


def _required(value: str | None, name: str) -> str:
    if not value:
        raise ValueError(f"CLAUSECHECK_{name.upper()} is required with the google provider")
    return value


def build_identity_provider(settings: Settings, clock: Clock) -> IdentityProvider:
    if settings.auth_provider == "fake":
        return FakeIdentityProvider()
    secret = settings.google_client_secret
    app = GoogleApp(
        _required(settings.google_client_id, "google_client_id"),
        _required(secret.get_secret_value() if secret else None, "google_client_secret"),
        settings.google_redirect_uri,
    )
    endpoints = GoogleEndpoints(
        settings.google_authorization_url,
        settings.google_token_url,
        settings.google_jwks_url,
        settings.google_issuers,
    )
    return GoogleIdentityProvider(app, endpoints, clock, timeout_s=settings.provider_timeout_s)


def build_tokens(settings: Settings, clock: Clock) -> Tokens:
    if settings.jwt_secret is not None:
        return Tokens(settings.jwt_secret.get_secret_value(), clock)
    if settings.auth_provider == "google":
        raise ValueError("CLAUSECHECK_JWT_SECRET is required with the google provider")
    return Tokens(secrets.token_urlsafe(RANDOM_SECRET_BYTES), clock)


def build_auth(
    settings: Settings,
    clock: Clock,
    identity: IdentityProvider,
    stores: tuple[UserRepository, QuotaRepository],
) -> AuthModule:
    users, quota = stores
    times = AuthTimes(
        timedelta(days=settings.session_ttl_days), timedelta(days=settings.guest_ttl_days)
    )
    limits = QuotaLimits(
        settings.guest_daily_questions, settings.user_daily_questions, settings.user_daily_uploads
    )
    service = AuthService(
        AuthDependencies(identity, users, quota, build_tokens(settings, clock), clock),
        limits,
        times,
    )
    cookies = CookieConfig(
        settings.cookie_secure, times.session_ttl, times.guest_ttl, settings.after_login_path
    )
    return build_auth_module(service, cookies)
