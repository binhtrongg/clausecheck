"""The request and reply bodies of DeepSeek chat completions, as they go over the wire."""

from typing import Literal

from pydantic import BaseModel

from adapters.providers.deepseek_stream import StreamOptions, StreamUsage
from ports.llm_client import ChatMessage, ToolCall


class WireImageUrl(BaseModel):
    url: str


class WireTextPart(BaseModel):
    type: Literal["text"] = "text"
    text: str


class WireImagePart(BaseModel):
    type: Literal["image_url"] = "image_url"
    image_url: WireImageUrl


class WireCalledFunction(BaseModel):
    name: str
    arguments: str


class WireToolCall(BaseModel):
    id: str
    type: Literal["function"] = "function"
    function: WireCalledFunction


class WireMessage(BaseModel):
    role: str
    content: str | list[WireTextPart | WireImagePart]
    tool_calls: list[WireToolCall] | None = None
    tool_call_id: str | None = None


class WireFunction(BaseModel):
    name: str
    description: str
    parameters: dict[str, object]


class WireTool(BaseModel):
    type: Literal["function"] = "function"
    function: WireFunction


class WireRequest(BaseModel):
    model: str
    messages: list[WireMessage]
    max_tokens: int
    temperature: float = 0.0
    # tool_choice is never sent: with "none" the model writes its call markup into the text.
    tools: list[WireTool] | None = None
    # How much the model reasons before it answers; absent means the provider's default (on).
    reasoning_effort: Literal["none", "low"] | None = None
    stream: bool | None = None
    stream_options: StreamOptions | None = None


class WireReplyMessage(BaseModel):
    content: str | None = None
    tool_calls: list[WireToolCall] | None = None


class WireChoice(BaseModel):
    message: WireReplyMessage
    finish_reason: str | None = None


class WireResponse(BaseModel):
    choices: list[WireChoice]
    usage: StreamUsage


def tool_calls_of(reply: WireReplyMessage) -> tuple[ToolCall, ...]:
    return tuple(
        ToolCall(id=c.id, name=c.function.name, arguments=c.function.arguments)
        for c in reply.tool_calls or []
    )


def wire_message(message: ChatMessage) -> WireMessage:
    calls = [
        WireToolCall(id=c.id, function=WireCalledFunction(name=c.name, arguments=c.arguments))
        for c in message.tool_calls
    ]
    return WireMessage(
        role=message.role,
        content=message.content,
        tool_calls=calls or None,
        tool_call_id=message.tool_call_id,
    )
