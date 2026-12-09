"""LLMClient port: text generation, and tool calling for the agent."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

Role = Literal["system", "user", "assistant", "tool"]


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    # JSON Schema of the arguments object.
    parameters: dict[str, object]


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    # Raw JSON written by the model; the tool validates it.
    arguments: str


@dataclass(frozen=True)
class ChatMessage:
    role: Role
    content: str
    # Set on assistant messages that asked for tools.
    tool_calls: tuple[ToolCall, ...] = ()
    # Set on "tool" messages: which call this is the result of.
    tool_call_id: str | None = None


@dataclass(frozen=True)
class LLMResponse:
    text: str
    input_tokens: int
    output_tokens: int
    # What the provider charged; None when the adapter does not report it.
    cost_usd: float | None = None
    # `text` may be empty when this is not.
    tool_calls: tuple[ToolCall, ...] = ()


class LLMClient(Protocol):
    model_id: str

    async def complete(self, messages: Sequence[ChatMessage]) -> LLMResponse: ...


class ToolLLMClient(LLMClient, Protocol):
    async def choose_tools(
        self, messages: Sequence[ChatMessage], tools: Sequence[ToolSpec]
    ) -> LLMResponse:
        """Either ask for tools (`tool_calls`) or answer with text."""
        ...
