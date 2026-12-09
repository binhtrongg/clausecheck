"""DeepSeek chat completions: the LLMClient and VisionOCR adapters."""

import base64
import logging
from collections.abc import AsyncIterator, Sequence
from typing import Literal

from pydantic import BaseModel

from adapters.providers.deepseek_stream import (
    FINISH_STOP,
    StreamOptions,
    StreamState,
    read_stream,
)
from adapters.providers.http import ProviderHttp
from adapters.providers.pricing import TokenPrice
from adapters.providers.usage import UsageMeter
from ports.clock import Clock
from ports.errors import PortError
from ports.llm_client import (
    ChatMessage,
    LLMResponse,
    StreamEnd,
    StreamPiece,
    TextChunk,
    ToolCall,
    ToolSpec,
)
from ports.vision_ocr import PageText

logger = logging.getLogger(__name__)

OCR_PROMPT = "Chép lại nguyên văn toàn bộ chữ trong ảnh, không thêm gì."
IMAGE_TYPES = frozenset({"image/png", "image/jpeg", "image/webp", "image/gif"})


class _ImageUrl(BaseModel):
    url: str


class _TextPart(BaseModel):
    type: Literal["text"] = "text"
    text: str


class _ImagePart(BaseModel):
    type: Literal["image_url"] = "image_url"
    image_url: _ImageUrl


class _CalledFunction(BaseModel):
    name: str
    arguments: str


class _ToolCall(BaseModel):
    id: str
    type: Literal["function"] = "function"
    function: _CalledFunction


class _Message(BaseModel):
    role: str
    content: str | list[_TextPart | _ImagePart]
    tool_calls: list[_ToolCall] | None = None
    tool_call_id: str | None = None


class _Function(BaseModel):
    name: str
    description: str
    parameters: dict[str, object]


class _Tool(BaseModel):
    type: Literal["function"] = "function"
    function: _Function


class _Request(BaseModel):
    model: str
    messages: list[_Message]
    max_tokens: int
    temperature: float = 0.0
    # tool_choice is never sent: with "none" the model writes its call markup into the text.
    tools: list[_Tool] | None = None
    stream: bool | None = None
    stream_options: StreamOptions | None = None


class _ReplyMessage(BaseModel):
    content: str | None = None
    tool_calls: list[_ToolCall] | None = None


class _Choice(BaseModel):
    message: _ReplyMessage
    finish_reason: str | None = None


class _Usage(BaseModel):
    prompt_tokens: int
    completion_tokens: int


class _Response(BaseModel):
    choices: list[_Choice]
    usage: _Usage


class DeepSeekChat:
    """One chat call, metered. Shared by the two adapters below."""

    def __init__(
        self,
        http: ProviderHttp,
        meter: UsageMeter,
        clock: Clock,
        *,
        base_url: str,
        model_id: str,
        price: TokenPrice,
        max_output_tokens: int,
    ) -> None:
        self._http = http
        self._meter = meter
        self._clock = clock
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self.model_id = model_id
        self._price = price
        self._max_tokens = max_output_tokens

    async def send(self, messages: list[_Message], tools: list[_Tool] | None = None) -> LLMResponse:
        self._meter.check()
        request = _Request(
            model=self.model_id, messages=messages, max_tokens=self._max_tokens, tools=tools
        )
        response = await self._http.post(self._url, request, _Response)
        usage = response.usage
        multiplier = self._price.multiplier(self._clock.now())
        cost = self._price.cost(usage.prompt_tokens, usage.completion_tokens, multiplier)
        self._meter.record(
            input_tokens=usage.prompt_tokens,
            output_tokens=usage.completion_tokens,
            cost_usd=cost,
        )
        choice = response.choices[0] if response.choices else None
        calls = _tool_calls(choice.message) if choice else ()
        empty = choice is None or not (choice.message.content or calls)
        if choice is None or empty or choice.finish_reason == "length":
            reason = choice.finish_reason if choice else "no choices"
            raise PortError(f"{self.model_id} gave no complete text (finish_reason={reason})")
        return LLMResponse(
            text=choice.message.content or "",
            tool_calls=calls,
            input_tokens=usage.prompt_tokens,
            output_tokens=usage.completion_tokens,
            cost_usd=cost,
        )

    async def stream(self, messages: list[_Message]) -> AsyncIterator[StreamPiece]:
        """The answer in pieces, metered. A stream that breaks is charged for what is known."""
        self._meter.check()
        request = _Request(
            model=self.model_id,
            messages=messages,
            max_tokens=self._max_tokens,
            stream=True,
            stream_options=StreamOptions(),
        )
        state = StreamState()
        try:
            lines = self._http.stream_lines(self._url, request)
            async for piece in read_stream(lines, state):
                yield TextChunk(piece)
        finally:
            end = self._book_stream(state)
        if state.finish_reason != FINISH_STOP or not state.done or end is None:
            reason = state.finish_reason or ("no end marker" if not state.done else "no usage")
            raise PortError(f"{self.model_id} stream did not finish cleanly ({reason})")
        yield end

    def _book_stream(self, state: StreamState) -> StreamEnd | None:
        usage = state.usage
        if usage is None:
            logger.warning("%s: stream gave no usage, its cost is not counted", self.model_id)
            return None
        multiplier = self._price.multiplier(self._clock.now())
        cost = self._price.cost(usage.prompt_tokens, usage.completion_tokens, multiplier)
        self._meter.record(
            input_tokens=usage.prompt_tokens, output_tokens=usage.completion_tokens, cost_usd=cost
        )
        return StreamEnd(usage.prompt_tokens, usage.completion_tokens, cost)


def _tool_calls(reply: _ReplyMessage) -> tuple[ToolCall, ...]:
    return tuple(
        ToolCall(id=c.id, name=c.function.name, arguments=c.function.arguments)
        for c in reply.tool_calls or []
    )


def _message(message: ChatMessage) -> _Message:
    calls = [
        _ToolCall(id=c.id, function=_CalledFunction(name=c.name, arguments=c.arguments))
        for c in message.tool_calls
    ]
    return _Message(
        role=message.role,
        content=message.content,
        tool_calls=calls or None,
        tool_call_id=message.tool_call_id,
    )


class DeepSeekLLM:
    def __init__(self, chat: DeepSeekChat) -> None:
        self._chat = chat
        self.model_id = chat.model_id

    async def complete(self, messages: Sequence[ChatMessage]) -> LLMResponse:
        return await self._chat.send([_message(m) for m in messages])

    def stream(self, messages: Sequence[ChatMessage]) -> AsyncIterator[StreamPiece]:
        return self._chat.stream([_message(m) for m in messages])

    async def choose_tools(
        self, messages: Sequence[ChatMessage], tools: Sequence[ToolSpec]
    ) -> LLMResponse:
        declared = [
            _Tool(
                function=_Function(name=t.name, description=t.description, parameters=t.parameters)
            )
            for t in tools
        ]
        return await self._chat.send([_message(m) for m in messages], declared)


class DeepSeekOCR:
    """Single images only; scanned PDFs are rendered to images by the caller."""

    def __init__(self, chat: DeepSeekChat) -> None:
        self._chat = chat
        self.model_id = chat.model_id

    async def extract(self, data: bytes, mime_type: str) -> list[PageText]:
        if mime_type not in IMAGE_TYPES:
            raise PortError(f"unsupported image type {mime_type!r}")
        url = f"data:{mime_type};base64,{base64.b64encode(data).decode()}"
        parts: list[_TextPart | _ImagePart] = [
            _TextPart(text=OCR_PROMPT),
            _ImagePart(image_url=_ImageUrl(url=url)),
        ]
        response = await self._chat.send([_Message(role="user", content=parts)])
        return [PageText(page_no=1, text=response.text)]
