"""LLMClient port: text generation, and tool calling for the agent."""

from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol, runtime_checkable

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
class CallStats:
    """What a provider reports about one call beyond its token totals; used for measurements."""

    cache_hit_tokens: int = 0
    # None when the provider did not say.
    reasoning_tokens: int | None = None
    # From sending the request to the first piece of the reply, reasoning included. Only a
    # streamed call has it.
    first_token_ms: int | None = None


@dataclass(frozen=True)
class LLMResponse:
    text: str
    input_tokens: int
    output_tokens: int
    # What the provider charged; None when the adapter does not report it.
    cost_usd: float | None = None
    # `text` may be empty when this is not.
    tool_calls: tuple[ToolCall, ...] = ()
    stats: CallStats | None = None


class LLMClient(Protocol):
    model_id: str

    async def complete(self, messages: Sequence[ChatMessage]) -> LLMResponse: ...


class ToolLLMClient(LLMClient, Protocol):
    async def choose_tools(
        self, messages: Sequence[ChatMessage], tools: Sequence[ToolSpec]
    ) -> LLMResponse:
        """Either ask for tools (`tool_calls`) or answer with text."""
        ...


@dataclass(frozen=True)
class CompletionLimits:
    """Per-call limits for a small side task, such as naming a conversation."""

    max_output_tokens: int
    # "none" asks the provider not to reason before it answers.
    reasoning_effort: Literal["none"] | None = None


@runtime_checkable
class LimitedLLMClient(LLMClient, Protocol):
    async def complete_limited(
        self, messages: Sequence[ChatMessage], limits: CompletionLimits
    ) -> LLMResponse:
        """Like `complete`, with its own output cap and reasoning effort."""
        ...


@dataclass(frozen=True)
class TextChunk:
    """A piece of the answer, in order."""

    text: str


@dataclass(frozen=True)
class StreamEnd:
    """Last piece of a stream that finished: what the provider counted and charged."""

    input_tokens: int
    output_tokens: int
    cost_usd: float | None = None
    stats: CallStats | None = None


StreamPiece = TextChunk | StreamEnd


@runtime_checkable
class StreamingLLMClient(LLMClient, Protocol):
    def stream(self, messages: Sequence[ChatMessage]) -> AsyncIterator[StreamPiece]:
        """Text pieces, then one StreamEnd. Raises PortError if the stream breaks off."""
        ...
