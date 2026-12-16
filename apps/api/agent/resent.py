"""Which parts of the law the planner has already been sent, so that they are not sent twice.

A result is a repeat only when every character it would show, and every amendment line, was
shown before. A search may match other clauses of a known article: those are sent in full.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field

from agent.planner_prompt import tool_result_text
from agent.prompts import chunk_amendment_lines
from retrieval.search import RetrievedArticle


def _shown_chars(article: RetrievedArticle, limit: int) -> dict[str, int]:
    """Characters of each chunk that fit when the chunks are joined and cut at `limit`."""
    shown: dict[str, int] = {}
    start = 0
    for chunk in article.chunks:
        shown[chunk.chunk_id] = max(0, min(len(chunk.text), limit - start))
        start += len(chunk.text) + 1
    return shown


def _amendments(article: RetrievedArticle) -> set[str]:
    return {line for chunk in article.chunks for line in chunk_amendment_lines(chunk)[:1]}


def reference_line(article: RetrievedArticle) -> str:
    title = article.chunks[0].article_title
    return f"Điều {article.article_no}. {title} (nội dung đã gửi ở kết quả trước)"


@dataclass
class SentText:
    """Built up result by result, in the order the planner reads them."""

    _chars: dict[str, int] = field(default_factory=dict)
    _amendments: dict[int, set[str]] = field(default_factory=dict)

    def covers(self, article: RetrievedArticle, limit: int) -> bool:
        sent = self._amendments.get(article.article_no)
        if sent is None or not _amendments(article) <= sent:
            return False
        return all(
            chars <= self._chars.get(chunk_id, 0)
            for chunk_id, chars in _shown_chars(article, limit).items()
        )

    def add(self, article: RetrievedArticle, limit: int) -> None:
        for chunk_id, chars in _shown_chars(article, limit).items():
            self._chars[chunk_id] = max(chars, self._chars.get(chunk_id, 0))
        self._amendments.setdefault(article.article_no, set()).update(_amendments(article))


# Logged with the four numbers of `Repeats`, for a measurement to read from the record's args.
REPEATS_MESSAGE = "planner input repeats: same_round=%d chars=%d earlier_rounds=%d chars=%d"


@dataclass(frozen=True)
class Shown:
    """One article as a result shows it."""

    article: RetrievedArticle
    preview_chars: int
    note: str | None = None

    def saving(self) -> int:
        """Characters a reference line in its place would spare."""
        notes = {self.article.article_no: self.note} if self.note else None
        full = tool_result_text((self.article,), self.preview_chars, notes)
        short = "\n".join(filter(None, (reference_line(self.article), self.note)))
        return max(0, len(full) - len(short))


@dataclass(frozen=True)
class Repeats:
    """Articles in one planning call's input that an earlier place in it had already shown."""

    same_round_articles: int = 0
    same_round_chars: int = 0
    earlier_rounds_articles: int = 0
    earlier_rounds_chars: int = 0


def count_repeats(rounds: Iterable[Iterable[Shown]]) -> Repeats:
    """`rounds` holds what each planning round added. A repeat is put down to an earlier round
    when earlier rounds alone had shown it, and to its own round otherwise."""
    earlier, everything = SentText(), SentText()
    same = [0, 0]
    before = [0, 0]
    for shown_in_round in rounds:
        items = tuple(shown_in_round)
        for item in items:
            if earlier.covers(item.article, item.preview_chars):
                before = [before[0] + 1, before[1] + item.saving()]
            elif everything.covers(item.article, item.preview_chars):
                same = [same[0] + 1, same[1] + item.saving()]
            everything.add(item.article, item.preview_chars)
        for item in items:
            earlier.add(item.article, item.preview_chars)
    return Repeats(same[0], same[1], before[0], before[1])
