"""The health endpoint responds without any external service."""

import httpx

from app.config import Settings
from app.main import create_app


async def test_health_returns_ok() -> None:
    app = create_app(Settings.model_validate({}))
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
