"""Event types of the SSE protocol, a Pydantic union discriminated by `type`.

Only the events the current pipeline emits are defined; `ping` is sent as an SSE comment.
"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

ErrorCode = Literal["upstream_error", "internal_error", "budget_exceeded"]


class _Event(BaseModel):
    v: Literal[1] = 1  # protocol version
    run_id: str
    seq: int = Field(ge=1)
    ts: datetime


class StepBlock(BaseModel):
    type: Literal["step"] = "step"
    kind: Literal["rewrite_query", "plan", "search_law", "get_article"]
    label: str


class TextBlock(BaseModel):
    type: Literal["text"] = "text"


class CitationBlock(BaseModel):
    type: Literal["citation"] = "citation"
    law_id: str
    article_no: int
    clause_no: str | None = None


Block = Annotated[StepBlock | TextBlock | CitationBlock, Field(discriminator="type")]


class TextDelta(BaseModel):
    type: Literal["text_delta"] = "text_delta"
    text: str


class StatusDelta(BaseModel):
    type: Literal["status"] = "status"
    text: str


Delta = Annotated[TextDelta | StatusDelta, Field(discriminator="type")]


class Usage(BaseModel):
    input_tokens: int
    output_tokens: int


class RunStart(_Event):
    type: Literal["run_start"] = "run_start"


class BlockStart(_Event):
    type: Literal["block_start"] = "block_start"
    id: str
    parent_id: str | None = None
    block: Block


class BlockDelta(_Event):
    type: Literal["block_delta"] = "block_delta"
    id: str
    delta: Delta


class BlockStop(_Event):
    type: Literal["block_stop"] = "block_stop"
    id: str


class RunDelta(_Event):
    type: Literal["run_delta"] = "run_delta"
    usage: Usage
    stop_reason: Literal["end_turn"]


class RunStop(_Event):
    type: Literal["run_stop"] = "run_stop"


class ErrorEvent(_Event):
    type: Literal["error"] = "error"
    code: ErrorCode
    retryable: bool


Event = Annotated[
    RunStart | BlockStart | BlockDelta | BlockStop | RunDelta | RunStop | ErrorEvent,
    Field(discriminator="type"),
]
