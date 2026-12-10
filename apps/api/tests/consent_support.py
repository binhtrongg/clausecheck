"""Accept the data notice the way the web app does, so that a client may chat and upload."""

import httpx


async def accept_notice(client: httpx.AsyncClient) -> None:
    """Accept for whoever the client is now: signing in or dropping cookies asks again."""
    me = (await client.get("/api/me")).json()
    reply = await client.post(
        "/api/consent", json={"notice_version": me["consent"]["notice"]["version"]}
    )
    assert reply.status_code == 204, reply.text
