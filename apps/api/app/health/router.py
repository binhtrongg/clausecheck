"""/health says the process is alive; /health/ready says it can do its work."""

from fastapi import APIRouter, Response

from app.health.service import HealthService
from contract.models import Alive, Ready

SERVICE_UNAVAILABLE = 503


def health_router(service: HealthService) -> APIRouter:
    router = APIRouter()

    @router.get("/health")
    async def alive() -> Alive:
        # Nothing is checked: a failing dependency must not make the process look dead.
        return Alive(status="ok")

    @router.get("/health/ready", responses={SERVICE_UNAVAILABLE: {"model": Ready}})
    async def ready(response: Response) -> Ready:
        result = await service.ready()
        if result.status != "ok":
            response.status_code = SERVICE_UNAVAILABLE
        return result

    return router
