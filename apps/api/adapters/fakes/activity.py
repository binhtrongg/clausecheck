"""In-memory run log and feedback."""

from ports.feedback_repository import Feedback
from ports.run_log import RunRecord


class InMemoryRunLog:
    def __init__(self) -> None:
        self.runs: dict[str, RunRecord] = {}

    async def record(self, run: RunRecord) -> None:
        self.runs[run.run_id] = run

    async def get(self, run_id: str) -> RunRecord | None:
        return self.runs.get(run_id)


class InMemoryFeedbackRepository:
    def __init__(self) -> None:
        self._feedback: dict[str, Feedback] = {}

    async def save(self, feedback: Feedback) -> None:
        self._feedback[feedback.run_id] = feedback

    async def get(self, run_id: str) -> Feedback | None:
        return self._feedback.get(run_id)
