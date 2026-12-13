"""The server does not start with the fake sign-in on a site that is not localhost."""

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.site_address import is_local_site_address

LOCAL = ["localhost", "LocalHost", "localhost:8443", "http://localhost", "127.0.0.1", "[::1]"]


@pytest.mark.parametrize("address", LOCAL)
def test_local_addresses_are_recognised(address: str) -> None:
    assert is_local_site_address(address)


@pytest.mark.parametrize(
    "address", ["example.com", "https://example.com", ":80", "localhost.example.com", "203.0.113.7"]
)
def test_other_addresses_are_not_local(address: str) -> None:
    assert not is_local_site_address(address)


def test_fake_sign_in_on_a_public_domain_is_refused_with_the_variables_to_set() -> None:
    with pytest.raises(ValidationError) as caught:
        Settings(auth_provider="fake", site_address="clausecheck.example.com")
    message = str(caught.value)
    assert "CLAUSECHECK_AUTH_PROVIDER" in message and "SITE_ADDRESS" in message


def test_fake_sign_in_is_allowed_on_localhost_and_by_default() -> None:
    assert Settings().auth_provider == "fake"
    assert Settings(auth_provider="fake", site_address="localhost").site_address == "localhost"


def test_google_sign_in_is_allowed_on_a_public_domain() -> None:
    settings = Settings.model_validate(
        {
            "auth_provider": "google",
            "site_address": "clausecheck.example.com",
            "google_redirect_uri": "https://clausecheck.example.com/api/auth/google/callback",
            "allowed_origins": ("https://clausecheck.example.com",),
        }
    )
    assert settings.auth_provider == "google"
