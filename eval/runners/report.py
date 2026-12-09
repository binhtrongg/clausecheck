"""The saved result of one eval run."""

from datetime import datetime

from pydantic import BaseModel

from eval.metrics.retrieval import GroupScore, Miss


class RunConfig(BaseModel):
    split: str = "dev"
    embedder_provider: str
    embedder_id: str
    embedder_dim: int
    generator_provider: str
    generator_model: str
    reranker: str
    rerank_candidates: int | None = None  # absent in the first reports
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
    # The kinds of step the run showed, in order (guard, plan, search_law, calc, ...).
    steps: list[str] = []
    # Generation attempts, when a truncated reply was retried.
    attempts: int = 1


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
