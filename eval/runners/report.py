"""The saved result of one eval run."""

from datetime import datetime

from pydantic import BaseModel

from eval.metrics.retrieval import GroupScore, Miss
from ports.run_log import RunTimings


class RunConfig(BaseModel):
    split: str = "dev"
    embedder_provider: str
    embedder_id: str
    embedder_dim: int
    generator_provider: str
    generator_model: str
    reranker: str
    rerank_candidates: int | None = None  # absent in the first reports
    explicit_article_lookup: bool = False
    judge: str | None = None
    vector_store: str
    top_k: int
    retrieval_mode: str = "dense"
    sparse_tokenizer: str | None = None
    rrf_k: int | None = None
    rewrite_mode: str = "off"
    rewrite_prompt_version: str | None = None
    chunking: str
    prompt_version: str
    # Planner prompt and limits, when agentic search is on.
    agent: str | None = None
    # True when answers are the delivery configuration's streamed text; older reports are not.
    streaming: bool = False
    git_commit: str


class Usage(BaseModel):
    estimated_usd: float
    cost_usd: float
    session_usd: float
    requests: int
    input_tokens: int
    output_tokens: int
    neurons: float
    neurons_today: float


class ToolCallRecord(BaseModel):
    name: str
    argument: str
    articles: list[int]


class SearchRecord(BaseModel):
    tool_calls: list[ToolCallRecord]
    planner_calls: int
    input_tokens: int
    output_tokens: int
    stop_reason: str
    used_fallback: bool
    # Absent from reports saved before the flag existed.
    search_limit_reached: bool = False


class TokenCheck(BaseModel):
    """One streamed call: the tokens we estimated from characters, and the ones counted."""

    estimated_input: int
    estimated_output: int
    counted_input: int
    counted_output: int


class CallTrace(BaseModel):
    """One model call as the runner saw it. Times are from the start of the question."""

    step: str
    # Planning calls of the question so far, this one included; None for the answer.
    round: int | None = None
    start_ms: int
    duration_ms: int
    # First piece of the reply, reasoning included, and first visible text. Only a streamed
    # call has them: the calls that choose tools are not streamed.
    first_token_ms: int | None = None
    first_text_ms: int | None = None
    input_tokens: int | None = None
    cached_tokens: int | None = None
    output_tokens: int | None = None
    reasoning_tokens: int | None = None
    # The error's type name when the call failed.
    error: str | None = None


class ToolTrace(BaseModel):
    """`embed`, `qdrant`, `rerank`, or `step:<kind>` for a step the run showed."""

    kind: str
    start_ms: int
    duration_ms: int
    # An embedding served from the disk cache.
    cached: bool = False


class RepeatTrace(BaseModel):
    """Articles one planning call was sent although an earlier place in it had them."""

    same_round_articles: int
    same_round_chars: int
    earlier_rounds_articles: int
    earlier_rounds_chars: int


class AnswerRecord(BaseModel):
    id: str
    text: str
    citations: list[str]
    ungrounded: list[int]
    rejected_text: str | None
    llm_calls: int
    input_tokens: int
    output_tokens: int
    # The pipeline cannot read attachments yet, so such answers are not comparable.
    attachment_ignored: bool
    # Text is what was streamed to the user, not the whole checked answer.
    streamed: bool = False
    # Measured by the agentic comparison only.
    context: list[int] = []
    context_chars: int | None = None
    seconds: float | None = None
    cost_usd: float | None = None
    search: SearchRecord | None = None
    # Seconds from the start of the run to the first text the user would see.
    first_text_seconds: float | None = None
    # Ids of the pending amendments whose notices were put in the prompt.
    amendment_ids: list[str] = []
    token_checks: list[TokenCheck] = []
    # The kinds of step the run showed, in order (guard, plan, search_law, calc, ...).
    steps: list[str] = []
    # Generation attempts, when a truncated reply was retried.
    attempts: int = 1
    # Every model and tool call of every attempt; absent from older reports.
    calls: list[CallTrace] = []
    tool_traces: list[ToolTrace] = []
    repeats: list[RepeatTrace] = []
    # Where this answer came among the arms of a comparison, for the same question.
    arm_position: int | None = None
    # Stage durations of the attempt that answered, as the chat records them.
    timings: RunTimings | None = None


class QuestionResult(BaseModel):
    id: str
    group: str
    expected: list[int]
    core: list[int] = []
    ranked: list[int]
    label_verified: bool
    question: str = ""
    # The model's rewrite, when query rewriting is on.
    rewritten: str | None = None
    removed_numbers: list[str] = []
    answer: AnswerRecord | None = None
    error: str | None = None


class Report(BaseModel):
    started_at: datetime
    config: RunConfig
    usage: Usage
    stopped_early: str | None
    summary: list[GroupScore]
    misses: list[Miss]
    results: list[QuestionResult]
