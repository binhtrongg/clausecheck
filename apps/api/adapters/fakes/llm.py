"""Scripted fake LLM: returns canned replies in order. No network calls."""

from collections.abc import Sequence

from ports.errors import PortError
from ports.llm_client import ChatMessage, LLMResponse, ToolCall, ToolSpec

# A reply is a text, or the tool calls the model asks for.
Reply = str | tuple[ToolCall, ...]


class ScriptedLLM:
    model_id = "fake/scripted"

    def __init__(self, replies: Sequence[Reply]) -> None:
        self._replies = list(replies)
        self.requests: list[list[ChatMessage]] = []

    async def complete(self, messages: Sequence[ChatMessage]) -> LLMResponse:
        response = self._next(messages)
        if response.tool_calls:
            raise PortError("ScriptedLLM: a tool call was scripted where text was expected")
        return response

    async def choose_tools(
        self, messages: Sequence[ChatMessage], tools: Sequence[ToolSpec]
    ) -> LLMResponse:
        return self._next(messages)

    def _next(self, messages: Sequence[ChatMessage]) -> LLMResponse:
        if not self._replies:
            raise PortError("ScriptedLLM has no replies left")
        reply = self._replies.pop(0)
        self.requests.append(list(messages))
        text = reply if isinstance(reply, str) else ""
        return LLMResponse(
            text=text,
            tool_calls=() if isinstance(reply, str) else reply,
            input_tokens=sum(len(m.content.split()) for m in messages),
            output_tokens=len(text.split()),
        )
