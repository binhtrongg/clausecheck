"""Sign-in: the identity provider and the signed-token service."""

import hashlib
import hmac
import secrets
from datetime import timedelta

from adapters.fakes.identity import FakeIdentityProvider
from adapters.providers.google import GoogleApp, GoogleEndpoints, GoogleIdentityProvider
from app.auth.router import AuthModule, CookieConfig, build_auth_module
from app.auth.service import AuthDependencies, AuthService, AuthTimes
from app.auth.tokens import Tokens
from app.config import Settings
from app.consent.service import ConsentService
from app.quota.policy import QuotaLimits
from app.quota.service import QuotaService
from ports.clock import Clock
from ports.identity_provider import IdentityProvider
from ports.quota_repository import QuotaRepository
from ports.user_repository import UserRepository

RANDOM_SECRET_BYTES = 48
IP_KEY_LABEL = b"clausecheck-ip-quota"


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


def app_secret(settings: Settings) -> str:
    """The signing secret; without one, a random secret that lasts until the process stops."""
    if settings.jwt_secret is not None:
        return settings.jwt_secret.get_secret_value()
    if settings.auth_provider == "google":
        raise ValueError("CLAUSECHECK_JWT_SECRET is required with the google provider")
    return secrets.token_urlsafe(RANDOM_SECRET_BYTES)


def build_quota(
    settings: Settings, clock: Clock, repository: QuotaRepository, secret: str
) -> QuotaService:
    limits = QuotaLimits(
        settings.guest_cookie_daily_limit,
        settings.guest_ip_daily_limit,
        settings.user_daily_questions,
        settings.user_daily_uploads,
    )
    # A separate key, so that the hashed addresses cannot be used to forge a token.
    ip_key = hmac.new(secret.encode(), IP_KEY_LABEL, hashlib.sha256).digest()
    return QuotaService(repository, clock, limits, ip_key)


def build_auth(
    settings: Settings,
    clock: Clock,
    identity: IdentityProvider,
    parts: tuple[UserRepository, QuotaService, ConsentService, str],
) -> AuthModule:
    users, quota, consent, secret = parts
    times = AuthTimes(
        timedelta(days=settings.session_ttl_days), timedelta(days=settings.guest_ttl_days)
    )
    service = AuthService(
        AuthDependencies(identity, users, quota, consent, Tokens(secret, clock), clock), times
    )
    cookies = CookieConfig(
        settings.cookie_secure, times.session_ttl, times.guest_ttl, settings.after_login_path
    )
    return build_auth_module(service, cookies)
