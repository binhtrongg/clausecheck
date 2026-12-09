"""Google sign-in: OpenID Connect code flow with PKCE (Authlib) and id_token checks (joserfc)."""

import logging
import secrets
from dataclasses import dataclass

import httpx2
from authlib.integrations.base_client.errors import OAuthError
from authlib.integrations.httpx_client import AsyncOAuth2Client
from joserfc import jwt
from joserfc.errors import JoseError
from joserfc.jwk import KeySet, KeySetSerialization
from joserfc.jwt import JWTClaimsRegistry
from pydantic import BaseModel, ValidationError

from ports.clock import Clock
from ports.identity_provider import Identity, LoginFailedError, LoginFlow, LoginStart

logger = logging.getLogger(__name__)

SCOPE = "openid email profile"
CHALLENGE_METHOD = "S256"
SIGNING_ALGORITHM = "RS256"
VERIFIER_BYTES = 48


@dataclass(frozen=True)
class GoogleEndpoints:
    authorization: str
    token: str
    jwks: str
    issuers: tuple[str, ...]


@dataclass(frozen=True)
class GoogleApp:
    client_id: str
    client_secret: str
    redirect_uri: str


class _IdClaims(BaseModel):
    sub: str
    email: str | None = None
    email_verified: bool = False
    name: str | None = None


class _TokenResponse(BaseModel):
    id_token: str


class GoogleIdentityProvider:
    def __init__(
        self,
        app: GoogleApp,
        endpoints: GoogleEndpoints,
        clock: Clock,
        *,
        timeout_s: float,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        self._app = app
        self._endpoints = endpoints
        self._clock = clock
        self._timeout_s = timeout_s
        self._transport = transport

    def _client(self, *, with_secret: bool) -> AsyncOAuth2Client:
        return AsyncOAuth2Client(
            client_id=self._app.client_id,
            client_secret=self._app.client_secret if with_secret else None,
            redirect_uri=self._app.redirect_uri,
            scope=SCOPE,
            code_challenge_method=CHALLENGE_METHOD,
            timeout=self._timeout_s,
            transport=self._transport,
        )

    def begin(self) -> LoginStart:
        flow = LoginFlow(
            state=secrets.token_urlsafe(24),
            nonce=secrets.token_urlsafe(24),
            code_verifier=secrets.token_urlsafe(VERIFIER_BYTES),
        )
        client = self._client(with_secret=False)
        url, _ = client.create_authorization_url(
            self._endpoints.authorization,
            state=flow.state,
            code_verifier=flow.code_verifier,
            nonce=flow.nonce,
        )
        return LoginStart(url, flow)

    async def complete(self, code: str, flow: LoginFlow) -> Identity:
        try:
            async with self._client(with_secret=True) as client:
                token = await client.fetch_token(
                    self._endpoints.token, code=code, code_verifier=flow.code_verifier
                )
                keys = await _get_keys(client, self._endpoints.jwks)
            id_token = _TokenResponse.model_validate(token).id_token
            return self._identity(id_token, KeySet.import_key_set(keys), flow.nonce)
        except (OAuthError, httpx2.HTTPError, JoseError, ValidationError, ValueError) as exc:
            # Only the type is logged: messages may carry the code or token.
            logger.warning("google login refused: %s", type(exc).__name__)
            raise LoginFailedError("google login failed") from exc

    def _identity(self, id_token: str, keys: KeySet, nonce: str) -> Identity:
        decoded = jwt.decode(id_token, keys, algorithms=[SIGNING_ALGORITHM])
        registry = JWTClaimsRegistry(
            now=int(self._clock.now().timestamp()),
            leeway=60,
            exp={"essential": True},
            iss={"essential": True, "values": list(self._endpoints.issuers)},
            aud={"essential": True, "value": self._app.client_id},
            nonce={"essential": True, "value": nonce},
        )
        registry.validate(decoded.claims)
        claims = _IdClaims.model_validate(decoded.claims)
        # An unverified address must not be shown as the user's own.
        email = claims.email if claims.email_verified else None
        return Identity(claims.sub, email, claims.name)


async def _get_keys(client: AsyncOAuth2Client, url: str) -> KeySetSerialization:
    response = await client.get(url)
    response.raise_for_status()
    document = _Keys.model_validate_json(response.content)
    return {"keys": document.keys}


class _Keys(BaseModel):
    keys: list[dict[str, str | list[str]]]
