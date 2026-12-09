"""Chooses the wording of each step of one run, from a seeded generator.

The seed is the run id, so a replayed run reads the same. Within a run a wording is not used
twice for the same step until all of them have been used, so two searches in one answer never
look alike.
"""

import random
from dataclasses import dataclass

from events.step_labels import ERROR_LABELS, VARIANTS, StepName


@dataclass(frozen=True)
class StepTicket:
    """The wording picked for one step; keeps the running and the done label paired."""

    step: StepName
    variant: int
    subject: str | None


class StepNarrator:
    def __init__(self, seed: str) -> None:
        self._random = random.Random(seed)
        self._used: dict[StepName, set[int]] = {}
        self._last: dict[StepName, int] = {}

    def pick(self, step: StepName, subject: str | None = None) -> StepTicket:
        total = len(VARIANTS[step])
        used = self._used.setdefault(step, set())
        fresh = [index for index in range(total) if index not in used]
        if not fresh:
            # Every wording was used: start over, but never repeat the one just shown.
            last = self._last.get(step)
            used.clear()
            fresh = [index for index in range(total) if index != last] or [0]
        index = self._random.choice(fresh)
        used.add(index)
        self._last[step] = index
        return StepTicket(step, index, subject)

    @staticmethod
    def running_label(ticket: StepTicket) -> str:
        template = VARIANTS[ticket.step][ticket.variant].running
        return template.format(subject=ticket.subject or "")

    @staticmethod
    def done_label(ticket: StepTicket, count_text: str = "") -> str:
        template = VARIANTS[ticket.step][ticket.variant].done
        return template.format(subject=ticket.subject or "", count=count_text)

    @staticmethod
    def error_label(ticket: StepTicket) -> str:
        return ERROR_LABELS[ticket.step]
