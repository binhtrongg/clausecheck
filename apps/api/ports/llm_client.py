"""LLMClient port: text generation. Tool calls are added with the agent step."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

Role = Literal["system", "user", "assistant"]


@dataclass(frozen=True)
class ChatMessage:
    role: Role
    content: str


@dataclass(frozen=True)
class LLMResponse:
    text: str
    input_tokens: int
    output_tokens: int


class LLMClient(Protocol):
    model_id: str

    async def complete(self, messages: Sequence[ChatMessage]) -> LLMResponse: ...
