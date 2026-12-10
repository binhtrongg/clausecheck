"""What a run carries besides the question: the user's side of the request."""

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field

from agent.attachments import AttachmentText
from agent.timings import StageTimings
from ports.llm_client import ChatMessage


@dataclass(frozen=True)
class Recall:
    """Of the whole conversation, only what a follow-up may refer to."""

    # The user's latest messages before this one, oldest first.
    questions: tuple[str, ...] = ()
    # Numbers of the articles found or cited in any turn, from the stored data.
    articles: tuple[int, ...] = ()
    last_answer: str = ""


@dataclass(frozen=True)
class RunContext:
    # Undoes the masking in the answer; None when nothing was masked.
    restore: Callable[[str], str] | None = None
    # Masked text of the attachments. Only the answer step reads it.
    attachments: tuple[AttachmentText, ...] = ()
    # Rule codes of the guard. Codes only, never the text that matched.
    flags: tuple[str, ...] = ()
    # Awaited, before the run ends, when the turn needed no search.
    on_no_search: Callable[[], Awaitable[None]] | None = None
    # What is remembered of the conversation, for the planner.
    recall: Recall = Recall()
    timings: StageTimings = field(default_factory=StageTimings)


@dataclass(frozen=True)
class AttachmentMeta:
    """All the planner may know of a file: that it exists, and how big."""

    pages: int
    tokens: int


@dataclass(frozen=True)
class SearchContext:
    history: Sequence[ChatMessage]
    attachments: tuple[AttachmentMeta, ...]
    flags: tuple[str, ...]
    recall: Recall = Recall()
    timings: StageTimings = field(default_factory=StageTimings)


def attachment_meta(attachments: Sequence[AttachmentText]) -> tuple[AttachmentMeta, ...]:
    return tuple(
        AttachmentMeta(len(a.pages), sum(len(p.text) for p in a.pages)) for a in attachments
    )
