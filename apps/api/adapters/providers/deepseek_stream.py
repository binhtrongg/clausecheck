"""Streamed chat completions of DeepSeek: server-sent lines to text pieces.

Format as in the DeepSeek API reference (api-docs.deepseek.com, checked 12/2026): lines
`data: {chunk}`, text in `choices[].delta.content`, `usage` null except on the last chunk when
`stream_options.include_usage` is set, and `data: [DONE]` at the end.
"""

import time
from collections.abc import AsyncIterator

from pydantic import BaseModel, ValidationError

from ports.errors import PortError

DATA_PREFIX = "data:"
DONE = "[DONE]"
# The only reason that means the text is whole; "length" and the others are cut-offs.
FINISH_STOP = "stop"
FINISH_LENGTH = "length"


class StreamOptions(BaseModel):
    include_usage: bool = True


class _Delta(BaseModel):
    content: str | None = None
    # The chain of thought: never shown or kept, only the time it starts is noted.
    reasoning_content: str | None = None


class _StreamChoice(BaseModel):
    delta: _Delta = _Delta()
    finish_reason: str | None = None


class _CompletionDetails(BaseModel):
    reasoning_tokens: int | None = None


class StreamUsage(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    # The context caching guide (api-docs.deepseek.com, checked 12/2026).
    prompt_cache_hit_tokens: int | None = None
    prompt_cache_miss_tokens: int | None = None
    # The chat completion reference (api-docs.deepseek.com, checked 12/2026).
    completion_tokens_details: _CompletionDetails | None = None

    def reasoning_tokens(self) -> int | None:
        details = self.completion_tokens_details
        return details.reasoning_tokens if details else None

    def cache_hits(self) -> int:
        """Without both counts, the whole prompt is taken as a miss, the dearer case."""
        if self.prompt_cache_hit_tokens is None or self.prompt_cache_miss_tokens is None:
            return 0
        return max(0, min(self.prompt_cache_hit_tokens, self.prompt_tokens))


class _Chunk(BaseModel):
    choices: list[_StreamChoice] = []
    usage: StreamUsage | None = None


class StreamState:
    """What the lines said so far."""

    def __init__(self) -> None:
        self.usage: StreamUsage | None = None
        self.finish_reason: str | None = None
        self.done = False
        # `time.monotonic()` of the first piece of reasoning or text.
        self.first_token_at: float | None = None


async def read_stream(lines: AsyncIterator[str], state: StreamState) -> AsyncIterator[str]:
    """Text pieces of the reply; `state` is filled in as the lines arrive."""
    async for line in lines:
        payload = _payload(line)
        if payload is None:
            continue
        if payload == DONE:
            state.done = True
            return
        chunk = _parse(payload)
        if chunk.usage is not None:
            state.usage = chunk.usage
        for choice in chunk.choices:
            state.finish_reason = choice.finish_reason or state.finish_reason
            if state.first_token_at is None and (
                choice.delta.content or choice.delta.reasoning_content
            ):
                state.first_token_at = time.monotonic()
            if choice.delta.content:
                yield choice.delta.content


def _payload(line: str) -> str | None:
    """The data of a line; blank lines and comments carry none."""
    if not line.startswith(DATA_PREFIX):
        return None
    return line.removeprefix(DATA_PREFIX).strip() or None


def _parse(payload: str) -> _Chunk:
    try:
        return _Chunk.model_validate_json(payload)
    except ValidationError as exc:
        raise PortError("provider stream had a chunk that does not fit") from exc
