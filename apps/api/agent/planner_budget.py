"""Keeps what the planner reads inside its token budget when references are fetched too.

The budget is the planner's input and output tokens added over all its rounds, and every round
sends the earlier tool results again. Only the planner's copy is cut here: the answer step
still gets every article.
"""

import json
import logging
import math
from collections.abc import Mapping, Sequence
from dataclasses import replace

from agent.planner_prompt import tool_result_text
from agent.tool_read import ToolRead, render_reads
from ports.llm_client import ChatMessage, ToolSpec

__all__ = ["PlannerBudget", "ToolRead"]

logger = logging.getLogger(__name__)

# Share of the budget at which the planner is given less to read.
TRIM_AT = 0.8
# What is left of a searched article once the fetched ones are gone and it is still too much.
SHORT_PREVIEW_CHARS = 400
# Real input tokens ran 3 to 6% over the estimate; the discount must not fall short of that.
DISCOUNT_MARGIN = 1.1


class PlannerBudget:
    def __init__(
        self,
        max_tokens: int,
        chars_per_token: float,
        *,
        keep_latest: bool = False,
        dedupe: bool = False,
    ) -> None:
        """`keep_latest`: results the planner has not seen yet are never shortened."""
        self._dedupe = dedupe
        self._keep_latest = keep_latest
        self._max_tokens = max_tokens
        self._chars_per_token = chars_per_token

    def estimate(self, messages: Sequence[ChatMessage], tools: Sequence[ToolSpec]) -> int:
        """Input tokens of one planning call, rounded up."""
        chars = sum(len(message.content) for message in messages)
        chars += sum(len(c.name) + len(c.arguments) for m in messages for c in m.tool_calls)
        for tool in tools:
            schema = json.dumps(tool.parameters, ensure_ascii=False)
            chars += len(tool.name) + len(tool.description) + len(schema)
        return math.ceil(chars / self._chars_per_token)

    def fit(
        self,
        messages: list[ChatMessage],
        tools: Sequence[ToolSpec],
        reads: tuple[ToolRead, ...],
        spent: int,
        citations: Mapping[int, int],
    ) -> tuple[list[ChatMessage], tuple[ToolRead, ...]]:
        """The messages for the next call and what they now show.

        Fetched articles go first, the least cited first; only then are the searched ones
        shortened, oldest first. `citations` counts who cites each fetched article.
        """
        limit = self._max_tokens * TRIM_AT
        kept = list(reads)
        if spent + self.estimate(messages, tools) <= limit:
            return messages, reads
        # Later reads and later places first among equals, as they were ranked lower.
        candidates = [
            (index, article.article_no)
            for index, read in reversed(list(enumerate(kept)))
            for article in reversed(read.fetched)
            if article.article_no not in read.hidden
        ]
        candidates.sort(key=lambda item: citations.get(item[1], 0))
        hidden = shortened = 0
        for index, number in candidates:
            kept[index] = replace(kept[index], hidden=kept[index].hidden | {number})
            messages = _with_reads(messages, kept, self._dedupe)
            hidden += 1
            if spent + self.estimate(messages, tools) <= limit:
                break
        latest = _latest_calls(messages) if self._keep_latest else frozenset()
        # Searches before whole articles, and the oldest first among each.
        for index in sorted(range(len(kept)), key=lambda i: kept[i].whole):
            read = kept[index]
            if spent + self.estimate(messages, tools) <= limit:
                break
            if read.call_id in latest:
                continue
            if read.preview_chars > SHORT_PREVIEW_CHARS:
                kept[index] = replace(read, preview_chars=SHORT_PREVIEW_CHARS)
                messages = _with_reads(messages, kept, self._dedupe)
                shortened += 1
        logger.info(
            "planner context trimmed: %d fetched articles hidden, %d results shortened",
            hidden,
            shortened,
        )
        return messages, tuple(kept)

    def fetched_tokens(self, reads: Sequence[ToolRead]) -> int:
        """What the fetched articles add to one call; not charged against the planner."""
        chars = sum(
            len(read.text()) - len(tool_result_text(read.searched, read.preview_chars))
            for read in reads
            if read.fetched
        )
        return math.ceil(chars / self._chars_per_token * DISCOUNT_MARGIN)


def _latest_calls(messages: Sequence[ChatMessage]) -> frozenset[str]:
    """The ids of the calls the planner made last, whose results it is about to read."""
    asked = next((m.tool_calls for m in reversed(messages) if m.tool_calls), ())
    return frozenset(call.id for call in asked)


def _with_reads(
    messages: list[ChatMessage], reads: Sequence[ToolRead], dedupe: bool
) -> list[ChatMessage]:
    """Every result is written again: shortening one may bring back what a later one left out."""
    texts = dict(zip((r.call_id for r in reads), render_reads(reads, dedupe), strict=True))
    return [
        replace(message, content=texts[message.tool_call_id])
        if message.tool_call_id in texts
        else message
        for message in messages
    ]
