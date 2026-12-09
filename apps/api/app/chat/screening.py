"""Run the guard on a question and its history, and report what it decided."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from events.emitter import RunEmitter
from events.schema import StatusDelta, StepBlock
from ports.input_guard import GuardDecision, InputGuard, PlaceholderMap
from ports.llm_client import ChatMessage

GUARD_LABEL = "Đang kiểm tra câu hỏi"
BLOCKED_STATUS = "câu hỏi bị chặn"
FLAGGED_STATUS = "đã gắn cờ để kiểm tra thêm"
CLEAR_STATUS = "không có vấn đề"
PII_PREFIX = "pii_"


def _identity(text: str) -> str:
    return text


@dataclass(frozen=True)
class Screened:
    """What a run may use: text for providers, and how to undo the masking in the answer."""

    # None when no guard is configured.
    decision: GuardDecision | None
    question: str
    history: tuple[ChatMessage, ...]
    restore: Callable[[str], str] = _identity

    @property
    def blocked(self) -> bool:
        return self.decision is not None and self.decision.action == "block"

    @property
    def flags(self) -> tuple[str, ...]:
        """Rule codes for the planner. Only codes, never the text that matched."""
        return tuple(flag.rule for flag in self.decision.flags) if self.decision else ()


def _status(decision: GuardDecision) -> str:
    if decision.action == "block":
        return BLOCKED_STATUS
    masked = sum(f.count for f in decision.flags if f.rule.startswith(PII_PREFIX))
    if masked:
        return f"đã che {masked} thông tin cá nhân"
    return FLAGGED_STATUS if decision.flags else CLEAR_STATUS


class Screener:
    def __init__(self, guard: InputGuard | None) -> None:
        self._guard = guard

    async def screen(self, question: str, history: Sequence[ChatMessage]) -> Screened:
        if self._guard is None:
            return Screened(None, question, tuple(history))
        # History first, in order, so that a value gets the same placeholder in every turn.
        session = PlaceholderMap()
        masked_history = tuple(
            replace(message, content=self._guard.mask(message.content, session))
            for message in history
        )
        decision = await self._guard.check(question, "question", session)
        return Screened(decision, decision.masked_text, masked_history, session.restore)

    async def report(self, emitter: RunEmitter, screened: Screened) -> None:
        """A step with the decision; the status holds a rule count, never the matched text."""
        if screened.decision is None:
            return
        async with emitter.block(StepBlock(kind="guard", label=GUARD_LABEL)) as block_id:
            await emitter.delta(block_id, StatusDelta(text=_status(screened.decision)))
