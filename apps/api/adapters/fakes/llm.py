"""Scripted fake LLM: returns canned replies in order. No network calls."""

from collections.abc import Sequence

from ports.errors import PortError
from ports.llm_client import ChatMessage, LLMResponse


class ScriptedLLM:
    model_id = "fake/scripted"

    def __init__(self, replies: Sequence[str]) -> None:
        self._replies = list(replies)

    async def complete(self, messages: Sequence[ChatMessage]) -> LLMResponse:
        if not self._replies:
            raise PortError("ScriptedLLM has no replies left")
        text = self._replies.pop(0)
        return LLMResponse(
            text=text,
            input_tokens=sum(len(m.content.split()) for m in messages),
            output_tokens=len(text.split()),
        )
