"""Tell a local site address from a public one (the SITE_ADDRESS of the Caddyfile)."""

from urllib.parse import urlsplit

LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def is_local_site_address(address: str) -> bool:
    """True for `localhost`, `127.0.0.1` and `::1`, with or without a scheme or a port.

    A bare port such as `:80` names no host and listens on every interface, so it is not local.
    """
    text = address.strip().lower()
    host = urlsplit(text if "//" in text else f"//{text}").hostname
    return host in LOCAL_HOSTS
