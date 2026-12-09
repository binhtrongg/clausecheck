"""What the search graph reports while it runs. These are ours, not LangGraph's event format."""

from dataclasses import dataclass

from agent.tools import ToolRequest
from retrieval.search import RetrievedArticle


@dataclass(frozen=True)
class PlanStarted:
    pass


@dataclass(frozen=True)
class PlanFinished:
    tool_calls: int
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class ToolStarted:
    request: ToolRequest


@dataclass(frozen=True)
class ToolFinished:
    request: ToolRequest
    articles: tuple[RetrievedArticle, ...]
    calculation: str | None = None


Progress = PlanStarted | PlanFinished | ToolStarted | ToolFinished
