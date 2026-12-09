"""Run the guard on a question and its history, and report what it decided."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from agent.attachments import AttachmentText
from events.emitter import RunEmitter
from events.schema import StatusDelta, StepBlock
from ports.input_guard import GuardDecision, InputGuard, PlaceholderMap
from ports.llm_client import ChatMessage
from ports.vision_ocr import PageText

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
    # Text of the attachments for the provider: masked, never given to the planner.
    attachments: tuple[AttachmentText, ...] = ()
    # Rules that fired on the attachments' text. Only flagged: a real contract may look odd.
    file_flags: tuple[str, ...] = ()

    @property
    def blocked(self) -> bool:
        return self.decision is not None and self.decision.action == "block"

    @property
    def flags(self) -> tuple[str, ...]:
        """Rule codes for the planner. Only codes, never the text that matched."""
        own = tuple(flag.rule for flag in self.decision.flags) if self.decision else ()
        return own + self.file_flags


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

    async def screen(
        self,
        question: str,
        history: Sequence[ChatMessage],
        attachments: Sequence[AttachmentText] = (),
    ) -> Screened:
        if self._guard is None:
            return Screened(None, question, tuple(history), attachments=tuple(attachments))
        # History first, in order, so that a value gets the same placeholder in every turn.
        session = PlaceholderMap()
        masked_history = tuple(
            replace(message, content=self._guard.mask(message.content, session))
            for message in history
        )
        decision = await self._guard.check(question, "question", session)
        masked, file_flags = await self._screen_files(self._guard, attachments, session)
        return Screened(
            decision, decision.masked_text, masked_history, session.restore, masked, file_flags
        )

    @staticmethod
    async def _screen_files(
        guard: InputGuard, attachments: Sequence[AttachmentText], session: PlaceholderMap
    ) -> tuple[tuple[AttachmentText, ...], tuple[str, ...]]:
        masked: list[AttachmentText] = []
        rules: dict[str, None] = {}
        for attachment in attachments:
            pages: list[PageText] = []
            for page in attachment.pages:
                decision = await guard.check(page.text, "file_text", session)
                pages.append(PageText(page.page_no, decision.masked_text))
                rules.update(dict.fromkeys(f.rule for f in decision.flags))
            masked.append(AttachmentText(attachment.number, tuple(pages)))
        return tuple(masked), tuple(rules)

    async def report(self, emitter: RunEmitter, screened: Screened) -> None:
        """A step with the decision; the status holds a rule count, never the matched text."""
        if screened.decision is None:
            return
        async with emitter.block(StepBlock(kind="guard", label=GUARD_LABEL)) as block_id:
            await emitter.delta(block_id, StatusDelta(text=_status(screened.decision)))
