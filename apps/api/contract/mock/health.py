"""Liveness and readiness of the mock: always well."""

from fastapi import APIRouter

from contract.models import Alive, Ready

router = APIRouter()


@router.get("/health")
async def alive() -> Alive:
    return Alive(status="ok")


@router.get("/health/ready", responses={503: {"model": Ready}})
async def ready() -> Ready:
    return Ready(status="ok", checks={"postgres": "ok", "qdrant": "ok"})
