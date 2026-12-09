"""The health endpoint responds without any external service."""

import time

import httpx
from fastapi import FastAPI

from adapters.fakes.readiness import FakeProbe
from app.composition import build_container
from app.composition.container import Container
from app.config import Settings
from app.health.router import health_router
from app.health.service import HealthService
from app.main import create_app
from contract.models import Ready
from ports.readiness import ReadinessProbe


async def test_health_returns_ok() -> None:
    app = create_app(Settings.model_validate({}))
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def _app_with(*probes: ReadinessProbe, timeout_s: float = 1.0) -> FastAPI:
    app = FastAPI()
    app.include_router(health_router(HealthService(probes, timeout_s)))
    return app


def _client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def test_ready_is_200_when_every_dependency_answers() -> None:
    app = _app_with(FakeProbe("postgres"), FakeProbe("qdrant"))
    async with _client(app) as client:
        reply = await client.get("/health/ready")
    assert reply.status_code == 200
    assert Ready.model_validate(reply.json()) == Ready(
        status="ok", checks={"postgres": "ok", "qdrant": "ok"}
    )


async def test_ready_is_503_and_names_the_dependency_that_failed() -> None:
    app = _app_with(FakeProbe("postgres"), FakeProbe("qdrant", fails=True))
    async with _client(app) as client:
        reply = await client.get("/health/ready")
    assert reply.status_code == 503
    assert Ready.model_validate(reply.json()).checks == {"postgres": "ok", "qdrant": "failed"}
    assert "down" not in reply.text  # the error text stays in the server, not in the answer


async def test_a_dependency_that_does_not_answer_in_time_is_a_timeout_not_a_hang() -> None:
    app = _app_with(FakeProbe("postgres"), FakeProbe("qdrant", delay_s=30), timeout_s=0.05)
    async with _client(app) as client:
        started = time.monotonic()
        reply = await client.get("/health/ready")
        took = time.monotonic() - started
    assert reply.status_code == 503
    assert Ready.model_validate(reply.json()).checks["qdrant"] == "timeout"
    assert took < 2


async def test_liveness_ignores_a_failing_dependency() -> None:
    app = _app_with(FakeProbe("postgres", fails=True))
    async with _client(app) as client:
        reply = await client.get("/health")
    assert (reply.status_code, reply.json()) == (200, {"status": "ok"})


async def test_the_default_app_is_ready_and_asks_nothing_but_postgres_and_qdrant() -> None:
    app = create_app(Settings.model_validate({}))
    container: Container = app.state.container
    assert {probe.name for probe in container.readiness} <= {"postgres", "qdrant"}
    async with _client(app) as client:
        reply = await client.get("/health/ready")
    assert (reply.status_code, reply.json()["status"]) == (200, "ok")


async def test_the_qdrant_and_postgres_probes_are_part_of_a_real_configuration() -> None:
    settings = Settings.model_validate(
        {"vector_store": "qdrant", "storage": "postgres", "POSTGRES_PASSWORD": "x"}
    )
    names = {probe.name for probe in build_container(settings).readiness}
    assert names == {"postgres", "qdrant"}
