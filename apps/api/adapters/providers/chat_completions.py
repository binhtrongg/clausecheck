"""LLMClient adapter for any endpoint that speaks the chat/completions protocol.

Only `model` and `messages` are sent: temperature, response_format and token limits are not
assumed to exist, so the prompt has to ask for the output format and the caller to check it.
"""

import re
from collections.abc import Sequence
from urllib.parse import urlsplit

from pydantic import BaseModel

from adapters.providers.http import ProviderHttp
from ports.errors import PortError
from ports.llm_client import ChatMessage, LLMResponse

LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
# A code fence around the whole reply: formatting a model adds when it cannot be forced to JSON.
_FENCED = re.compile(r"\A\s*```[a-zA-Z]*\s*\n(?P<body>.*)\n\s*```\s*\Z", re.DOTALL)


def is_local(base_url: str) -> bool:
    return urlsplit(base_url).hostname in LOCAL_HOSTS


class _Message(BaseModel):
    role: str
    content: str


class _Request(BaseModel):
    model: str
    messages: list[_Message]


class _ReplyMessage(BaseModel):
    content: str | None = None


class _Choice(BaseModel):
    message: _ReplyMessage
    finish_reason: str | None = None


class _Usage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0


class _Response(BaseModel):
    choices: list[_Choice]
    usage: _Usage | None = None


class ChatCompletionsLLM:
    def __init__(self, http: ProviderHttp, *, base_url: str, model_id: str) -> None:
        self._http = http
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self.model_id = model_id

    async def complete(self, messages: Sequence[ChatMessage]) -> LLMResponse:
        request = _Request(
            model=self.model_id,
            messages=[_Message(role=m.role, content=m.content) for m in messages],
        )
        response = await self._http.post(self._url, request, _Response)
        choice = response.choices[0] if response.choices else None
        if choice is None or not choice.message.content or choice.finish_reason == "length":
            reason = choice.finish_reason if choice else "no choices"
            raise PortError(f"{self.model_id} gave no complete text (finish_reason={reason})")
        text = choice.message.content
        fenced = _FENCED.match(text)
        usage = response.usage or _Usage()
        return LLMResponse(
            text=fenced["body"] if fenced else text,
            input_tokens=usage.prompt_tokens,
            output_tokens=usage.completion_tokens,
            cost_usd=None,
        )
