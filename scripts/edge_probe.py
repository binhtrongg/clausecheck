"""Requests made from inside the Docker network by scripts/check_edge.sh.

Standard library only, so that it runs in the API image. Usage (stdin is this file):
    python - health URL
    python - login URL FORWARDED_FOR     (prints the status of GET /api/auth/google/login)
    python - stream URL                  (prints when each event of a slow SSE run arrived)
    python - ready URL                   (prints the status and body of GET /health/ready)
    python - page URL                    (prints the status and whether the web app is served)
"""

import json
import sys
import time
import urllib.error
import urllib.request

ACCEPTED_ENCODINGS = "gzip, deflate, zstd, br"
SLOW_QUESTION = "mock:long"
TIMEOUT_S = 30


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


def _status(request: urllib.request.Request) -> int:
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=TIMEOUT_S) as response:
            return int(response.status)
    except urllib.error.HTTPError as error:
        return error.code


def health(url: str) -> None:
    with urllib.request.urlopen(url, timeout=TIMEOUT_S) as response:  # noqa: S310  # fixed http URL
        print(response.status, response.read().decode())


def login(url: str, forwarded_for: str) -> None:
    request = urllib.request.Request(url, headers={"X-Forwarded-For": forwarded_for})
    print(_status(request))


def ready(url: str) -> None:
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT_S) as response:  # noqa: S310
            print(response.status, response.read().decode())
    except urllib.error.HTTPError as error:
        print(error.code, error.read().decode())


def page(url: str) -> None:
    with urllib.request.urlopen(url, timeout=TIMEOUT_S) as response:  # noqa: S310  # fixed http URL
        print(response.status, 'id="root"' in response.read().decode())


def _consent_cookie(url: str) -> str:
    """Accept the data notice, without which the API refuses to chat."""
    root = url.removesuffix("/chat")
    with urllib.request.urlopen(f"{root}/me", timeout=TIMEOUT_S) as response:  # noqa: S310
        version = json.load(response)["consent"]["notice"]["version"]
    request = urllib.request.Request(
        f"{root}/consent",
        data=json.dumps({"notice_version": version}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:  # noqa: S310
        cookies = response.headers.get_all("Set-Cookie") or []
    return "; ".join(cookie.split(";")[0] for cookie in cookies)


def stream(url: str) -> None:
    cookie = _consent_cookie(url)
    body = json.dumps({"question": SLOW_QUESTION}).encode()
    headers = {"Content-Type": "application/json", "Accept-Encoding": ACCEPTED_ENCODINGS}
    headers["Cookie"] = cookie
    request = urllib.request.Request(url, data=body, headers=headers)
    started = time.monotonic()
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:  # noqa: S310
        print("content-encoding:", response.headers.get("Content-Encoding", "none"))
        for raw in response:
            if raw.startswith(b"event:"):
                print(f"{time.monotonic() - started:.2f}", raw.decode().strip())


if __name__ == "__main__":
    command, *arguments = sys.argv[1:]
    commands = {
        "health": health,
        "login": login,
        "stream": stream,
        "page": page,
        "ready": ready,
    }
    commands[command](*arguments)
