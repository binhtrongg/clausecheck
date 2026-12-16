"""The limits of one search, and what the graph carries from node to node."""

from dataclasses import dataclass
from typing import TypedDict

from agent.timings import StageTimings
from agent.tool_read import ToolRead
from ports.llm_client import ChatMessage, ToolCall
from retrieval.search import RetrievedArticle


@dataclass(frozen=True)
class SearchLimits:
    max_tool_calls: int = 3
    # The calculators have a budget of their own, so that a calculation never costs a search.
    max_calc_calls: int = 2
    # read_articles calls, apart from both.
    max_read_calls: int = 3
    # Planner input and output tokens together; no new planning round once reached.
    max_planner_tokens: int = 30_000
    max_seconds: float = 60.0
    # Characters of each article the planner reads. The answer step gets the full chunks.
    preview_chars: int = 1500
    # To estimate what a planning call will send; used only when references are fetched.
    chars_per_token: float = 2.3


class SearchState(TypedDict):
    messages: list[ChatMessage]
    pending: tuple[ToolCall, ...]
    calls_used: int
    calc_used: int
    article_reads: int
    # Planning rounds that ran a tool.
    tool_rounds: int
    # False when a round did nothing (every call was refused), so that the loop can end.
    progressed: bool
    planner_tokens: int
    # Whether the first round may end the turn without a search.
    offer_no_search: bool
    # Whether the planner is told about the calculators.
    offer_calc: bool
    # Articles that searches and reads returned, and those fetched as their references.
    searched: tuple[int, ...]
    expanded: tuple[int, ...]
    # Articles named to the planner as references of a search result.
    linked: tuple[int, ...]
    # The results the planner may be given less of, and what fetched articles have cost it.
    reads: tuple[ToolRead, ...]
    discounted_tokens: int
    # Whether a round is kept for the calculators should the searches or the tokens run out,
    # and what has been found, which that round is told about.
    reserve_calc: bool
    # plan_once: what the first round did, and whether the question came with a file.
    first_round_searches: int
    # Planning calls made so far, the ones that chose nothing included.
    planning_calls: int
    first_round_articles: int
    has_attachment: bool
    found: tuple[RetrievedArticle, ...]
    # What the user wrote, which a calculator checks its values against.
    user_texts: tuple[str, ...]
    timings: StageTimings
