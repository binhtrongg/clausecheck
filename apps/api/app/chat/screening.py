"""Run the guard on a question and its history, and report what it decided."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from agent.attachments import AttachmentText
from agent.context import Recall
from events.emitter import RunEmitter
from events.step_labels import (
    GUARD_BLOCKED_LABEL,
    GUARD_CLEAR_DETAIL,
    GUARD_FLAGGED_LABEL,
    masked_personal_info,
)
from ports.input_guard import GuardDecision, InputGuard, PlaceholderMap
from ports.llm_client import ChatMessage
from ports.vision_ocr import PageText

PII_PREFIX = "pii_"
NOTHING_RECALLED = Recall()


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
    # Masked like the history.
    recall: Recall = Recall()

    @property
    def blocked(self) -> bool:
        return self.decision is not None and self.decision.action == "block"

    @property
    def flags(self) -> tuple[str, ...]:
        """Rule codes for the planner. Only codes, never the text that matched."""
        own = tuple(flag.rule for flag in self.decision.flags) if self.decision else ()
        return own + self.file_flags


class Screener:
    def __init__(self, guard: InputGuard | None) -> None:
        self._guard = guard

    async def screen(
        self,
        question: str,
        history: Sequence[ChatMessage],
        attachments: Sequence[AttachmentText] = (),
        recall: Recall = NOTHING_RECALLED,
    ) -> Screened:
        if self._guard is None:
            return Screened(
                None, question, tuple(history), attachments=tuple(attachments), recall=recall
            )
        # History first, in order, so that a value gets the same placeholder in every turn.
        session = PlaceholderMap()
        masked_history = tuple(
            replace(message, content=self._guard.mask(message.content, session))
            for message in history
        )
        masked_recall = Recall(
            tuple(self._guard.mask(text, session) for text in recall.questions),
            recall.articles,
            self._guard.mask(recall.last_answer, session),
        )
        decision = await self._guard.check(question, "question", session)
        masked, file_flags = await self._screen_files(self._guard, attachments, session)
        return Screened(
            decision,
            decision.masked_text,
            masked_history,
            session.restore,
            masked,
            file_flags,
            masked_recall,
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
        decision = screened.decision
        async with emitter.step("guard") as block_id:
            if decision.action == "block":
                await emitter.end_step_with(block_id, GUARD_BLOCKED_LABEL, "", "error")
                return
            masked = sum(f.count for f in decision.flags if f.rule.startswith(PII_PREFIX))
            if masked:
                await emitter.end_step(block_id, detail=masked_personal_info(masked))
            elif decision.flags:
                await emitter.end_step_with(block_id, GUARD_FLAGGED_LABEL, "", "done")
            else:
                await emitter.end_step(block_id, detail=GUARD_CLEAR_DETAIL)
