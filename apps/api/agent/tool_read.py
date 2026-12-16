"""One search or article result as the planner reads it."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from agent.planner_prompt import tool_result_text
from agent.resent import Repeats, SentText, Shown, count_repeats, reference_line
from ports.llm_client import ChatMessage
from retrieval.search import RetrievedArticle


@dataclass(frozen=True)
class ToolRead:
    """One search or article result among the planner's messages."""

    call_id: str
    searched: tuple[RetrievedArticle, ...]
    fetched: tuple[RetrievedArticle, ...]
    preview_chars: int
    # Fetched articles the planner is told about by title only.
    hidden: frozenset[int] = frozenset()
    # Lines shown under searched articles, and one after them all.
    notes: Mapping[int, str] = field(default_factory=dict)
    footer: str = ""
    # The full text of articles the planner asked for.
    whole: bool = False

    def _article_text(self, article: RetrievedArticle, seen: SentText | None) -> str:
        note = self.notes.get(article.article_no)
        if seen is not None and seen.covers(article, self.preview_chars):
            # The references named under it may differ from last time, so they stay.
            return "\n".join(filter(None, (reference_line(article), note)))
        if seen is not None:
            seen.add(article, self.preview_chars)
        return tool_result_text((article,), self.preview_chars, self.notes)

    def _fetched_text(self, article: RetrievedArticle, seen: SentText | None) -> str:
        if article.article_no not in self.hidden:
            return self._article_text(article, seen)
        title = article.chunks[0].article_title
        return f"Điều {article.article_no}. {title} (đã lấy thêm theo dẫn chiếu)"

    def text(self, seen: SentText | None = None) -> str:
        """`seen` holds what earlier results sent; None sends every article again."""
        if self.searched:
            parts = [self._article_text(article, seen) for article in self.searched]
        else:
            parts = [tool_result_text((), self.preview_chars)]
        parts += [self._fetched_text(article, seen) for article in self.fetched]
        parts += [self.footer] if self.footer else []
        return "\n\n".join(parts)


def render_reads(reads: Sequence[ToolRead], dedupe: bool) -> list[str]:
    """The text of each result, in order; with `dedupe` a later one leaves repeats out."""
    seen = SentText() if dedupe else None
    return [read.text(seen) for read in reads]


def _shown(read: ToolRead) -> list[Shown]:
    articles = [*read.searched, *(a for a in read.fetched if a.article_no not in read.hidden)]
    return [Shown(a, read.preview_chars, read.notes.get(a.article_no)) for a in articles]


def repeats_in(messages: Sequence[ChatMessage], reads: Sequence[ToolRead]) -> Repeats:
    """What one planning call is sent more than once, by the round that asked for it."""
    by_call = {read.call_id: read for read in reads}
    rounds = (
        [
            shown
            for call in message.tool_calls
            if call.id in by_call
            for shown in _shown(by_call[call.id])
        ]
        for message in messages
        if message.tool_calls
    )
    return count_repeats(rounds)
