"""Scripted fake LLM: returns canned replies in order. No network calls."""

import asyncio
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass

from ports.errors import PortError
from ports.llm_client import (
    ChatMessage,
    CompletionLimits,
    LLMResponse,
    StreamEnd,
    StreamPiece,
    TextChunk,
    ToolCall,
    ToolSpec,
)

# Without a script, a text is streamed in pieces this long, so that tests meet cut words.
DEFAULT_PIECE_CHARS = 5


@dataclass(frozen=True)
class StreamScript:
    """A reply that streams exactly these pieces, then ends, fails or never ends."""

    chunks: tuple[str, ...]
    # Raised after the last piece instead of ending the stream.
    error: PortError | None = None
    # Awaited after the last piece; a test that never sets it holds the stream open.
    hold: asyncio.Event | None = None


# A reply is a text, or the tool calls the model asks for, or a scripted stream.
Reply = str | tuple[ToolCall, ...] | StreamScript


class ScriptedLLM:
    model_id = "fake/scripted"

    def __init__(self, replies: Sequence[Reply], *, fallback: str | None = None) -> None:
        """`fallback` answers once the script is used up, so that an offline stack can talk."""
        self._replies = list(replies)
        self._fallback = fallback
        self.requests: list[list[ChatMessage]] = []
        self.limits: list[CompletionLimits] = []

    def queue(self, *replies: Reply) -> None:
        """Add replies after the ones already waiting, for a test that gets the fake built."""
        self._replies.extend(replies)

    async def complete(self, messages: Sequence[ChatMessage]) -> LLMResponse:
        response = self._next(messages)
        if response.tool_calls:
            raise PortError("ScriptedLLM: a tool call was scripted where text was expected")
        return response

    async def complete_limited(
        self, messages: Sequence[ChatMessage], limits: CompletionLimits
    ) -> LLMResponse:
        """Same replies as `complete`; the limits are kept so that a test can check them."""
        self.limits.append(limits)
        # A side task has no use for the fallback: a title made of it would be wrong.
        if not self._replies:
            raise PortError("ScriptedLLM has no replies left")
        return await self.complete(messages)

    async def choose_tools(
        self, messages: Sequence[ChatMessage], tools: Sequence[ToolSpec]
    ) -> LLMResponse:
        return self._next(messages)

    async def stream(self, messages: Sequence[ChatMessage]) -> AsyncIterator[StreamPiece]:
        reply = self._pop(messages)
        if isinstance(reply, tuple):
            raise PortError("ScriptedLLM: a tool call was scripted where text was expected")
        script = reply if isinstance(reply, StreamScript) else _pieces(reply)
        for chunk in script.chunks:
            yield TextChunk(chunk)
        if script.hold is not None:
            await script.hold.wait()
        if script.error is not None:
            raise script.error
        text = "".join(script.chunks)
        yield StreamEnd(sum(len(m.content.split()) for m in messages), len(text.split()))

    def _pop(self, messages: Sequence[ChatMessage]) -> Reply:
        if not self._replies and self._fallback is None:
            raise PortError("ScriptedLLM has no replies left")
        self.requests.append(list(messages))
        return self._replies.pop(0) if self._replies else str(self._fallback)

    def _next(self, messages: Sequence[ChatMessage]) -> LLMResponse:
        reply = self._pop(messages)
        text = ""
        calls: tuple[ToolCall, ...] = ()
        if isinstance(reply, str):
            text = reply
        elif isinstance(reply, StreamScript):
            text = "".join(reply.chunks)
        else:
            calls = reply
        return LLMResponse(
            text=text,
            tool_calls=calls,
            input_tokens=sum(len(m.content.split()) for m in messages),
            output_tokens=len(text.split()),
        )


def _pieces(text: str) -> StreamScript:
    size = DEFAULT_PIECE_CHARS
    return StreamScript(tuple(text[i : i + size] for i in range(0, len(text), size)))
