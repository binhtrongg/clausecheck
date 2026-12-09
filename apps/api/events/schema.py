"""Event types of the SSE protocol, a Pydantic union discriminated by `type`.

The whole protocol of DESIGN section 7; `ping` is sent as an SSE comment.
"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

StepKind = Literal[
    "guard",
    "rewrite_query",
    "plan",
    "search_law",
    "get_article",
    "search_attachment",
    "calc",
    "verify",
    "web_search",
]
ErrorCode = Literal[
    "upstream_error", "internal_error", "budget_exceeded", "quota_exceeded", "input_blocked"
]


class _Event(BaseModel):
    v: Literal[1] = 1  # protocol version
    run_id: str
    seq: int = Field(ge=1)
    ts: datetime


class StepBlock(BaseModel):
    type: Literal["step"] = "step"
    kind: StepKind
    label: str


class ToolCallBlock(BaseModel):
    type: Literal["tool_call"] = "tool_call"
    kind: StepKind
    label: str


class SubagentBlock(BaseModel):
    type: Literal["subagent"] = "subagent"
    label: str


class TextBlock(BaseModel):
    type: Literal["text"] = "text"


class CitationBlock(BaseModel):
    type: Literal["citation"] = "citation"
    law_id: str
    article_no: int
    clause_no: str | None = None


Block = Annotated[
    StepBlock | ToolCallBlock | SubagentBlock | TextBlock | CitationBlock,
    Field(discriminator="type"),
]


class TextDelta(BaseModel):
    type: Literal["text_delta"] = "text_delta"
    text: str


class StatusDelta(BaseModel):
    type: Literal["status"] = "status"
    text: str


class ArgsDelta(BaseModel):
    type: Literal["args_delta"] = "args_delta"
    text: str


Delta = Annotated[TextDelta | StatusDelta | ArgsDelta, Field(discriminator="type")]


class Usage(BaseModel):
    input_tokens: int
    output_tokens: int


class RunStart(_Event):
    type: Literal["run_start"] = "run_start"
    conversation_id: str | None = None  # set once conversations are stored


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


class QuotaUpdate(_Event):
    type: Literal["quota_update"] = "quota_update"
    remaining: int = Field(ge=0)


class RunDelta(_Event):
    type: Literal["run_delta"] = "run_delta"
    usage: Usage
    stop_reason: Literal["end_turn"]


class TitleEvent(_Event):
    """The generated name of a new conversation; sent only while the run is still open."""

    type: Literal["title"] = "title"
    conversation_id: str
    title: str


class RunStop(_Event):
    type: Literal["run_stop"] = "run_stop"


class ErrorEvent(_Event):
    type: Literal["error"] = "error"
    code: ErrorCode
    message: str  # Vietnamese, shown to the user
    retryable: bool


Event = Annotated[
    RunStart
    | BlockStart
    | BlockDelta
    | BlockStop
    | QuotaUpdate
    | TitleEvent
    | RunDelta
    | RunStop
    | ErrorEvent,
    Field(discriminator="type"),
]
