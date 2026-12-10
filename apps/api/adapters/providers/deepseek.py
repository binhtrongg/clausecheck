"""DeepSeek chat completions: the LLMClient and VisionOCR adapters."""

import base64
import logging
import math
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel

from adapters.providers.deepseek_stream import (
    FINISH_LENGTH,
    FINISH_STOP,
    StreamOptions,
    StreamState,
    StreamUsage,
    read_stream,
)
from adapters.providers.http import ProviderHttp
from adapters.providers.pricing import TokenPrice
from adapters.providers.usage import UsageMeter
from ports.clock import Clock
from ports.errors import OutputTruncatedError, PortError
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
from ports.usage_meter import LlmCall
from ports.vision_ocr import PageText

logger = logging.getLogger(__name__)

# Only to estimate the cost of a stream that ended before the provider counted its tokens.


@dataclass(frozen=True)
class TokenEstimate:
    """How a stream that ends before the provider counted is priced.

    Output tokens include the reasoning the model does not send: `reasoning_factor` is the
    measured ratio of counted to sent-text tokens. Input and output have their own ratio.
    """

    input_chars_per_token: float = 2.3
    output_chars_per_token: float = 2.3
    reasoning_factor: float = 2.63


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
    # How much the model reasons before it answers; absent means the provider's default (on).
    reasoning_effort: Literal["none", "low"] | None = None
    stream: bool | None = None
    stream_options: StreamOptions | None = None


class _ReplyMessage(BaseModel):
    content: str | None = None
    tool_calls: list[_ToolCall] | None = None


class _Choice(BaseModel):
    message: _ReplyMessage
    finish_reason: str | None = None


class _Response(BaseModel):
    choices: list[_Choice]
    usage: StreamUsage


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
        estimate: TokenEstimate = TokenEstimate(),
        tool_step_reasoning: Literal["none", "low"] | None = None,
    ) -> None:
        self._estimate = estimate
        self._tool_step_reasoning = tool_step_reasoning
        self._http = http
        self._meter = meter
        self._clock = clock
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self.model_id = model_id
        self._price = price
        self._max_tokens = max_output_tokens

    async def send(
        self,
        messages: list[_Message],
        tools: list[_Tool] | None = None,
        limits: CompletionLimits | None = None,
    ) -> LLMResponse:
        self._meter.check()
        # Only the steps that choose tools get the lower effort; the answer is written as before.
        effort = self._tool_step_reasoning if tools else None
        max_tokens = self._max_tokens
        if limits is not None:
            effort = limits.reasoning_effort
            max_tokens = limits.max_output_tokens
        request = _Request(
            model=self.model_id,
            messages=messages,
            max_tokens=max_tokens,
            tools=tools,
            reasoning_effort=effort,
        )
        response = await self._http.post(self._url, request, _Response)
        usage = response.usage
        cost = self._book(usage)
        choice = response.choices[0] if response.choices else None
        calls = _tool_calls(choice.message) if choice else ()
        empty = choice is None or not (choice.message.content or calls)
        if choice is not None and choice.finish_reason == FINISH_LENGTH:
            raise OutputTruncatedError(
                f"{self.model_id} reply was cut at the output limit (finish_reason=length)"
            )
        if choice is None or empty:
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
        """The answer in pieces, metered. A stream that ends early is charged an estimate."""
        self._meter.check()
        request = _Request(
            model=self.model_id,
            messages=messages,
            max_tokens=self._max_tokens,
            stream=True,
            stream_options=StreamOptions(),
        )
        state = StreamState()
        sent_chars = 0
        try:
            lines = self._http.stream_lines(self._url, request)
            async for piece in read_stream(lines, state):
                sent_chars += len(piece)
                yield TextChunk(piece)
        finally:
            # Also on a cancel or an error: the provider charges for what it generated.
            prompt_chars = sum(_chars(message) for message in messages)
            end = self._book_stream(state, prompt_chars, sent_chars)
        if state.finish_reason == FINISH_LENGTH:
            raise OutputTruncatedError(
                f"{self.model_id} stream was cut at the output limit (finish_reason=length)"
            )
        if state.finish_reason != FINISH_STOP or not state.done:
            reason = state.finish_reason or "no end marker"
            raise PortError(f"{self.model_id} stream did not finish cleanly ({reason})")
        yield end

    def _book_stream(self, state: StreamState, prompt_chars: int, sent_chars: int) -> StreamEnd:
        # Rounded up, so the estimate errs on the side of the cap.
        figures = self._estimate
        guess = StreamUsage(
            prompt_tokens=math.ceil(prompt_chars / figures.input_chars_per_token),
            completion_tokens=math.ceil(
                sent_chars / figures.output_chars_per_token * figures.reasoning_factor
            ),
        )
        usage = state.usage
        estimated = usage is None
        if usage is None:
            usage = guess
            logger.warning("%s: stream gave no usage, cost is an estimate", self.model_id)
        else:
            # Both numbers, so that the factor can be checked against real counts over time.
            logger.info(
                "%s: tokens estimated %d in, %d out; counted %d in, %d out "
                "(chars/token %.2f in, %.2f out, reasoning x%.2f)",
                self.model_id,
                guess.prompt_tokens,
                guess.completion_tokens,
                usage.prompt_tokens,
                usage.completion_tokens,
                figures.input_chars_per_token,
                figures.output_chars_per_token,
                figures.reasoning_factor,
            )
        cost = self._book(usage, estimated=estimated)
        return StreamEnd(usage.prompt_tokens, usage.completion_tokens, cost)

    def _book(self, usage: StreamUsage, *, estimated: bool = False) -> float:
        """Price one call, meter it and log its token counts; the cost is returned."""
        call = LlmCall(usage.prompt_tokens, usage.completion_tokens, usage.cache_hits())
        multiplier = self._price.multiplier(self._clock.now())
        cost = self._price.cost(
            call.input_tokens, call.output_tokens, multiplier, call.cache_hit_tokens
        )
        self._meter.record_llm_call(call, cost_usd=cost, estimated=estimated)
        logger.info(
            "%s: llm call input=%d cache_hit=%d cache_miss=%d output=%d",
            self.model_id,
            call.input_tokens,
            call.cache_hit_tokens,
            call.cache_miss_tokens,
            call.output_tokens,
        )
        return cost


def _chars(message: _Message) -> int:
    if isinstance(message.content, str):
        return len(message.content)
    return sum(len(part.text) for part in message.content if isinstance(part, _TextPart))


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

    async def complete_limited(
        self, messages: Sequence[ChatMessage], limits: CompletionLimits
    ) -> LLMResponse:
        return await self._chat.send([_message(m) for m in messages], limits=limits)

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
