"""What the search graph reports while it runs. These are ours, not LangGraph's event format."""

from dataclasses import dataclass

from agent.tools import ToolRequest
from retrieval.search import RetrievedArticle


@dataclass(frozen=True)
class PlanStarted:
    # True when tool results are already in hand: the call then weighs them (an "evaluate"
    # step) rather than plans the first searches.
    evaluating: bool = False


@dataclass(frozen=True)
class PlanFinished:
    tool_calls: int
    input_tokens: int
    output_tokens: int
    evaluating: bool = False
    # Set when the model said that nothing has to be searched: the reply to the user.
    reply: str | None = None


@dataclass(frozen=True)
class ToolStarted:
    request: ToolRequest


@dataclass(frozen=True)
class ToolFinished:
    request: ToolRequest
    articles: tuple[RetrievedArticle, ...]
    calculation: str | None = None


Progress = PlanStarted | PlanFinished | ToolStarted | ToolFinished
