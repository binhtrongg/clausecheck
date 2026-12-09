"""Readiness: ask every dependency, in parallel, each with its own time limit."""

import asyncio
import logging
from collections.abc import Sequence

from contract.models import CheckResult, Ready
from ports.readiness import ReadinessProbe

logger = logging.getLogger(__name__)


class HealthService:
    def __init__(self, probes: Sequence[ReadinessProbe], timeout_s: float) -> None:
        self._probes = probes
        self._timeout_s = timeout_s

    async def ready(self) -> Ready:
        results = await asyncio.gather(*(self._run(probe) for probe in self._probes))
        checks = {probe.name: result for probe, result in zip(self._probes, results, strict=True)}
        healthy = all(result == "ok" for result in checks.values())
        return Ready(status="ok" if healthy else "unavailable", checks=checks)

    async def _run(self, probe: ReadinessProbe) -> CheckResult:
        try:
            async with asyncio.timeout(self._timeout_s):
                await probe.check()
        except TimeoutError:
            logger.warning("readiness: %s did not answer in %.1f s", probe.name, self._timeout_s)
            return "timeout"
        except Exception as exc:
            # Only the type is logged: the message may hold addresses or credentials.
            logger.warning("readiness: %s failed: %s", probe.name, type(exc).__name__)
            return "failed"
        return "ok"
