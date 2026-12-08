"""Counts tokens, money and neurons, and refuses to call once a cap is reached.

The session total and the neurons of the current UTC day are kept on disk, so the caps hold
across runs. Delete the ledger file to start a new session (the neuron count goes with it).
"""

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from pydantic import BaseModel

from ports.clock import Clock
from ports.errors import BudgetExceededError


@dataclass(frozen=True)
class Caps:
    run_usd: float
    session_usd: float
    daily_neurons: float


class _Ledger(BaseModel):
    session_usd: float = 0.0
    neuron_day: date | None = None
    neurons: float = 0.0


@dataclass
class RunUsage:
    requests: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    neurons: float = 0.0


class UsageMeter:
    def __init__(self, clock: Clock, caps: Caps, ledger_file: Path | None) -> None:
        self._clock = clock
        self.caps = caps
        self._file = ledger_file
        self.run = RunUsage()
        self._ledger = (
            _Ledger.model_validate_json(ledger_file.read_text(encoding="utf-8"))
            if ledger_file and ledger_file.exists()
            else _Ledger()
        )

    @property
    def session_usd(self) -> float:
        return self._ledger.session_usd

    def neurons_today(self) -> float:
        today = self._clock.now().date()
        return self._ledger.neurons if self._ledger.neuron_day == today else 0.0

    def check(self, *, usd: float = 0.0, neurons: float = 0.0) -> None:
        """Raise if spending this much more would break a cap."""
        checks = (
            ("run cost (USD)", self.run.cost_usd + usd, self.caps.run_usd),
            ("session cost (USD)", self.session_usd + usd, self.caps.session_usd),
            ("neurons today", self.neurons_today() + neurons, self.caps.daily_neurons),
        )
        for name, total, cap in checks:
            if total > cap:
                raise BudgetExceededError(f"{name} would reach {total:.4f}, cap {cap}")

    def record(
        self,
        *,
        input_tokens: int,
        cost_usd: float,
        output_tokens: int = 0,
        neurons: float = 0.0,
    ) -> None:
        self.run.requests += 1
        self.run.input_tokens += input_tokens
        self.run.output_tokens += output_tokens
        self.run.cost_usd += cost_usd
        self.run.neurons += neurons
        self._ledger = _Ledger(
            session_usd=self.session_usd + cost_usd,
            neuron_day=self._clock.now().date(),
            neurons=self.neurons_today() + neurons,
        )
        if self._file:
            self._file.parent.mkdir(parents=True, exist_ok=True)
            self._file.write_text(self._ledger.model_dump_json(), encoding="utf-8")
