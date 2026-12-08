"""DeepSeek chat completions: the LLMClient and VisionOCR adapters."""

import base64
from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel

from adapters.providers.http import ProviderHttp
from adapters.providers.pricing import TokenPrice
from adapters.providers.usage import UsageMeter
from ports.clock import Clock
from ports.errors import PortError
from ports.llm_client import ChatMessage, LLMResponse
from ports.vision_ocr import PageText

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


class _Message(BaseModel):
    role: str
    content: str | list[_TextPart | _ImagePart]


class _Request(BaseModel):
    model: str
    messages: list[_Message]
    max_tokens: int
    temperature: float = 0.0


class _ReplyMessage(BaseModel):
    content: str | None = None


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

    async def send(self, messages: list[_Message]) -> LLMResponse:
        self._meter.check()
        request = _Request(model=self.model_id, messages=messages, max_tokens=self._max_tokens)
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
        if choice is None or not choice.message.content or choice.finish_reason == "length":
            reason = choice.finish_reason if choice else "no choices"
            raise PortError(f"{self.model_id} gave no complete text (finish_reason={reason})")
        return LLMResponse(
            text=choice.message.content,
            input_tokens=usage.prompt_tokens,
            output_tokens=usage.completion_tokens,
            cost_usd=cost,
        )


class DeepSeekLLM:
    def __init__(self, chat: DeepSeekChat) -> None:
        self._chat = chat
        self.model_id = chat.model_id

    async def complete(self, messages: Sequence[ChatMessage]) -> LLMResponse:
        return await self._chat.send([_Message(role=m.role, content=m.content) for m in messages])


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
