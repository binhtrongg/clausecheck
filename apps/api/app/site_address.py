"""What a public site needs, and the check that tells a local site address from a public one."""

from urllib.parse import urlsplit

LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def is_local_site_address(address: str) -> bool:
    """True for `localhost`, `127.0.0.1` and `::1`, with or without a scheme or a port.

    A bare port such as `:80` names no host and listens on every interface, so it is not local.
    """
    text = address.strip().lower()
    host = urlsplit(text if "//" in text else f"//{text}").hostname
    return host in LOCAL_HOSTS


TRUSTED_NETWORKS_MISSING = (
    "CLAUSECHECK_TRUSTED_PROXY={proxy} needs CLAUSECHECK_TRUSTED_NETWORKS, the network Caddy "
    "connects from (Docker Compose sets it); without it no header would be believed."
)


def public_site_problem(
    site_address: str, auth_provider: str, sign_in_urls: tuple[str, ...]
) -> str | None:
    """Why this setup cannot face the public, or None.

    The fake sign-in would make every visitor the same user. With the real one, visitors come
    over https (Caddy itself may speak only http:80 behind a tunnel), so the sign-in redirect and
    the allowed origins must be https URLs of the public domain.
    """
    if is_local_site_address(site_address):
        return None
    if auth_provider == "fake":
        return (
            f"SITE_ADDRESS is {site_address!r}, which is not localhost, but "
            "CLAUSECHECK_AUTH_PROVIDER is 'fake': every visitor would be the same signed-in "
            "user. Set CLAUSECHECK_AUTH_PROVIDER=google (with the Google variables and "
            "CLAUSECHECK_JWT_SECRET), or use SITE_ADDRESS=localhost."
        )
    for url in sign_in_urls:
        if not url.startswith("https://"):
            return (
                f"{url!r} is used with SITE_ADDRESS {site_address!r}, where visitors use "
                "https: CLAUSECHECK_GOOGLE_REDIRECT_URI and every CLAUSECHECK_ALLOWED_ORIGINS "
                "entry must start with https:// and name the public domain."
            )
    return None
