"""Save a rating for a run, if the caller owns the run."""

from app.auth.subject import Subject
from app.feedback.errors import RunNotFoundError
from ports.clock import Clock
from ports.feedback_repository import Feedback, FeedbackRepository, Rating
from ports.run_log import RunLog


class FeedbackService:
    def __init__(self, run_log: RunLog, repository: FeedbackRepository, clock: Clock) -> None:
        self._run_log = run_log
        self._repository = repository
        self._clock = clock

    async def submit(self, subject: Subject, run_id: str, value: Rating, note: str | None) -> None:
        run = await self._run_log.get(run_id)
        if run is None or run.subject_id != subject.id:
            raise RunNotFoundError(run_id)
        # The subject comes from the run's owner, which was just checked against the caller.
        await self._repository.save(Feedback(run_id, subject.id, value, self._clock.now(), note))
