"""What a search found, however it was run."""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import zip_longest
from typing import Literal

from agent.tools import ToolName
from retrieval.search import RetrievedArticle

StopReason = Literal[
    "enough", "tool_limit", "token_budget", "time_budget", "planner_error", "round_cap"
]


@dataclass(frozen=True)
class ToolRecord:
    name: ToolName
    argument: str
    articles: tuple[int, ...]


@dataclass(frozen=True)
class SearchOutcome:
    articles: tuple[RetrievedArticle, ...]
    tool_calls: tuple[ToolRecord, ...]
    planner_calls: int
    input_tokens: int
    output_tokens: int
    stop_reason: StopReason
    # Texts of the calculators' results, which the answer must use as they are.
    calculations: tuple[str, ...] = ()
    # What the planner took the question to be; None for the tool-calling loop.
    intent: str | None = None
    # Set when nothing was found because the search was cut short: dense search was used.
    used_fallback: bool = False
    # Set when no search was needed: this is the whole answer.
    reply: str | None = None
    # Numbers of the articles fetched as cross-references; they are in `articles` too.
    expanded: tuple[int, ...] = ()
    # Every search call was used, whatever `stop_reason` says ended the loop.
    search_limit_reached: bool = False


def merge_articles(results: Sequence[Sequence[RetrievedArticle]]) -> list[RetrievedArticle]:
    """The union of all calls: every call's first article, then every second one, and so on."""
    merged: dict[int, RetrievedArticle] = {}
    for rank in zip_longest(*results):
        for article in rank:
            if article is None:
                continue
            known = merged.get(article.article_no)
            if known is None:
                merged[article.article_no] = article
                continue
            chunks = {c.chunk_id: c for c in (*known.chunks, *article.chunks)}
            merged[article.article_no] = RetrievedArticle(
                article.article_no, max(known.score, article.score), tuple(chunks.values())
            )
    return list(merged.values())
