"""Settings read from environment variables (prefix CLAUSECHECK_) or a local .env file.

Each role has its own provider, base URL and model. Providers default to offline fakes.
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, IPvAnyNetwork, SecretStr, model_validator
from pydantic_settings import SettingsConfigDict

from app.http.client_address import TrustedProxy
from app.retrieval_config import RetrievalSettings
from app.site_address import TRUSTED_NETWORKS_MISSING, public_site_problem
from contract.notice import DEFAULT_POLICY_URL

Profile = Literal["default", "shipping", "shipping_v2"]

# Frozen: measured on the test split at commit 244750e. Changes go in a new profile.
_SHIPPING: Mapping[str, bool | str] = {
    "agentic": True,
    "calc_tools": True,
    "pending_amendments": True,
    "input_guard": True,
    "pii_masking": True,
    "streaming": True,
    "auto_title": True,
    "planner": False,
    "planner_supplement": False,
    "reranker_provider": "none",
    "retrieval_mode": "dense",
}

# What `profile` sets, for each name. A value given on its own (environment, .env, argument)
# always wins over the profile, so one flag can still be turned off for a run.
PROFILES: Mapping[Profile, Mapping[str, bool | str | int]] = {
    "default": {},
    "shipping": _SHIPPING,
    # What the deployed app runs. Not measured yet.
    "shipping_v2": {
        **_SHIPPING,
        "persona_dam": True,
        "offtopic_skip": True,
        "followup_context": True,
        "xref_agentic": True,
        "calc_assumptions": True,
        "limit_notice": True,
        "flag_unverified": True,
        "max_search_calls": 4,
        "reserve_calc_round": True,
        # Turned on after one trial with the real model: 4 questions, 2 rounds, search step
        # only (docs/rag-decision-log.md). It showed no harm; the pipeline and the quality of
        # answers have not been measured.
        "user_article_hint": True,
    },
}


class Settings(RetrievalSettings):
    # Relative paths assume the working directory is apps/api; Docker overrides them.
    model_config = SettingsConfigDict(
        env_prefix="CLAUSECHECK_", env_file=("../../.env", ".env"), extra="ignore"
    )

    # One name for a set of flags. "shipping" is the configuration that is meant to be delivered
    # and measured; it does not change the defaults of the flags when it is not chosen.
    profile: Profile = "default"

    generator_provider: Literal["fake", "deepseek"] = "fake"
    generator_base_url: str = "https://api.deepseek.com"
    generator_model: str = "deepseek-flash"
    # Reasoning effort of the steps that choose tools (the planner). DeepSeek reasons by default
    # (`reasoning_effort` omitted = on); "none" turns it off, "low" limits it. Off until the
    # measurement on the dev set shows the quality does not drop.
    tool_step_reasoning: Literal["default", "none", "low"] = "default"
    generator_max_output_tokens: int = Field(default=4000, gt=0)  # includes reasoning tokens

    ocr_provider: Literal["fake", "deepseek", "tesseract"] = "fake"
    ocr_base_url: str = "https://api.deepseek.com"
    ocr_model: str = "deepseek-flash"

    embedder_provider: Literal["fake", "cloudflare"] = "fake"
    # "{account_id}" is replaced with cloudflare_account_id.
    embedder_base_url: str = "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai"
    embedder_model: str = "@cf/baai/bge-m3"
    embedder_dim: int = Field(default=1024, gt=0)
    embedding_cache_dir: Path | None = Path("../../data/cache/embeddings")

    vector_store: Literal["memory", "qdrant"] = "memory"
    qdrant_url: str = "http://localhost:6333"
    storage: Literal["memory", "postgres"] = "memory"
    postgres_host: str = "localhost"
    postgres_port: int = Field(default=5432, gt=0)
    # The POSTGRES_* names are shared with the postgres container, so they have no prefix.
    postgres_user: str = Field(default="clausecheck", validation_alias="POSTGRES_USER")
    postgres_password: SecretStr | None = Field(default=None, validation_alias="POSTGRES_PASSWORD")
    postgres_db: str = Field(default="clausecheck", validation_alias="POSTGRES_DB")
    collection_prefix: str = "laws"
    clock: Literal["system"] = "system"
    # Attachments live in file_store; "local" keeps them in file_store_dir across restarts.
    file_store: Literal["memory", "local"] = "memory"
    file_store_dir: Path = Path("../../data/cache/files")

    # Attachments. The limits are hard checks with no flag; see DESIGN 10.1 (b).
    upload_max_bytes: int = Field(default=10 * 1024 * 1024, gt=0)
    upload_max_pages: int = Field(default=30, gt=0)
    upload_max_image_pixels: int = Field(default=25_000_000, gt=0)
    attachment_ttl_hours: float = Field(default=24.0, gt=0)
    # A page with fewer characters than this has no text layer and goes to OCR.
    attachment_min_text_chars: int = Field(default=20, gt=0)
    attachment_render_dpi: int = Field(default=150, gt=0)
    attachment_ocr_concurrency: int = Field(default=3, gt=0)
    # Pages of one document that may be sent to paid OCR.
    attachment_ocr_max_pages: int = Field(default=10, gt=0)
    attachment_chars_per_token: float = Field(default=3.0, gt=0)
    # Direct mode puts the whole text in the prompt, up to this many tokens in all.
    attachment_direct_max_tokens: int = Field(default=30_000, gt=0)
    document_cleanup_interval_s: float = Field(default=3600.0, gt=0)
    deepseek_api_key: SecretStr | None = None
    # Sign-in. The fake provider needs no network; production uses google.
    auth_provider: Literal["fake", "google"] = "fake"
    # The address Caddy serves (SITE_ADDRESS); the compose file passes it on. Read only to
    # refuse the fake sign-in on a public site, where every visitor would be the same user.
    site_address: str = "localhost"
    google_client_id: str | None = None
    google_client_secret: SecretStr | None = None
    google_redirect_uri: str = "http://localhost:5173/api/auth/google/callback"
    # Taken from Google's OpenID discovery document on 2026-12-09.
    google_authorization_url: str = "https://accounts.google.com/o/oauth2/v2/auth"
    google_token_url: str = "https://oauth2.googleapis.com/token"
    google_jwks_url: str = "https://www.googleapis.com/oauth2/v3/certs"
    google_issuers: tuple[str, ...] = ("https://accounts.google.com", "accounts.google.com")
    # Without a secret, sessions use a random one and end when the server restarts.
    jwt_secret: SecretStr | None = None
    session_ttl_days: int = Field(default=1, gt=0)
    guest_ttl_days: int = Field(default=30, gt=0)
    cookie_secure: bool = True
    after_login_path: str = "/"
    # Where the data notice links to.
    data_policy_url: str = DEFAULT_POLICY_URL
    # Browser writes from any other Origin are refused with 403; no Origin passes.
    allowed_origins: tuple[str, ...] = ("http://localhost:5173",)
    # A guest is counted by cookie and by address; the address allows more, since it may be shared.
    guest_cookie_daily_limit: int = Field(default=3, ge=0)
    guest_ip_daily_limit: int = Field(default=30, ge=0)
    user_daily_questions: int = Field(default=10, ge=0)
    user_daily_uploads: int = Field(default=5, ge=0)
    # Proxies in front of the API whose headers name the caller: the networks they connect from
    # (Docker Compose sets the edge network), and who is behind them. "cloudflare" also believes
    # CF-Connecting-IP, but only from those networks. Off by default.
    trusted_networks: tuple[IPvAnyNetwork, ...] = ()
    trusted_proxy: TrustedProxy = "none"
    log_json: bool = False
    # Conversations are deleted this long after their last activity.
    guest_conversation_days: int = Field(default=7, gt=0)
    user_conversation_days: int = Field(default=30, gt=0)
    conversation_cleanup_interval_s: float = Field(default=3600.0, gt=0)
    # The newest answered turns that fit both limits go into the prompt as history.
    history_max_messages: int = Field(default=10, ge=0)
    history_token_budget: int = Field(default=2000, ge=0)
    history_chars_per_token: float = Field(default=3.0, gt=0)
    conversation_preview_chars: int = Field(default=80, gt=0)
    # Names a new conversation with one small call to the generator's model, after the first
    # question and apart from the answer. Off by default and for the eval, which must not make
    # the call; the shipping profile turns it on. A name that fails keeps the temporary one.
    auto_title: bool = False
    title_temp_chars: int = Field(default=40, gt=0)  # temporary name: start of the question
    title_max_chars: int = Field(default=60, gt=0)
    title_max_output_tokens: int = Field(default=24, gt=0)
    title_timeout_s: float = Field(default=4.0, gt=0)
    # A run is stopped after this long, and its conversation lock lapses a little later, so
    # that a run which vanished (client gone, process killed) cannot block a conversation.
    # Each readiness probe (Postgres, Qdrant) must answer within this time.
    ready_timeout_s: float = Field(default=2.0, gt=0)
    run_max_seconds: float = Field(default=240.0, gt=0)
    conversation_lock_buffer_s: float = Field(default=30.0, gt=0)
    # Requests per minute. Auth routes are limited per IP; chat per IP and per cookie.
    rate_limit_auth_per_ip: int = Field(default=20, gt=0)
    rate_limit_chat_per_ip: int = Field(default=30, gt=0)
    rate_limit_chat_per_cookie: int = Field(default=10, gt=0)
    rate_limit_upload_per_ip: int = Field(default=10, gt=0)
    cloudflare_account_id: SecretStr | None = None
    cloudflare_api_token: SecretStr | None = None
    cerebras_api_key: SecretStr | None = None
    provider_timeout_s: float = 90.0

    # List prices in USD per million tokens, from the providers' docs on 2026-12-09.
    # Update them together with the model names.
    deepseek_input_usd_per_mtok: float = 0.15
    deepseek_output_usd_per_mtok: float = 0.6
    # Input served from the prompt cache (pricing page, 2026-12-10); the peak multiplier applies.
    deepseek_cache_hit_usd_per_mtok: float = 0.003
    deepseek_peak_multiplier: float = 2.0
    embedder_usd_per_mtok: float = 0.012
    embedder_neurons_per_mtok: float = 1075
    reranker_usd_per_mtok: float = 0.003
    reranker_neurons_per_mtok: float = 283

    max_run_usd: float = 0.5
    max_session_usd: float = 1.5
    max_daily_neurons: float = 10_000
    # The API's cap per UTC day, in place of the session cap that eval and scripts use.
    max_daily_usd: float = 1.5
    usage_ledger_file: Path | None = Path("../../data/cache/usage.json")

    law_id: str = "lao-dong-2019"
    chunks_file: Path = Path("../../data/laws/parsed/chunks.jsonl")
    top_k: int = Field(default=5, gt=0)
    # Query rewriting: search with the rewrite, or with the question and the rewrite together.
    rewrite_mode: Literal["off", "rewrite", "combined"] = "off"
    # Off by default: the cache stores questions in clear text. The eval runner turns it on.
    rewrite_cache_dir: Path | None = None

    # Agentic search (LangGraph). Off by default until its measurement is accepted.
    agentic: bool = False
    # plan-v0 carries no hints. v1 (three kinds of side question) and v2 (one general sentence)
    # are kept for ablation only: their themes came from dev misses.
    agent_prompt_version: Literal["plan-v0", "plan-v1", "plan-v2"] = "plan-v0"
    # Rule-based guard on questions: length, prompt-injection patterns, hidden characters. On by
    # default: none of the 26 dev questions is blocked, masked or flagged. The ablation on answer
    # quality is still to do.
    input_guard: bool = True
    # Masks emails, phone numbers and labelled ID numbers before text leaves for a provider.
    pii_masking: bool = True
    guard_max_question_chars: int = Field(default=4000, gt=0)
    guard_base64_min_chars: int = Field(default=160, gt=0)  # a run this long is flagged
    # The planner: one model call that returns a search plan (DESIGN 3.3); queries run in
    # parallel. Off by default until the measurement is accepted. Replaces the tool loop as the
    # first step; the loop only supplements it when `planner_supplement` is on.
    planner: bool = False
    planner_supplement: bool = False
    planner_max_queries: int = Field(default=4, gt=0)
    planner_history_messages: int = Field(default=4, ge=0)
    planner_history_chars: int = Field(default=300, gt=0)
    # Send the answer to the user while the model writes it. Citations are checked at the end,
    # so an answer that cannot be verified is marked, not replaced.
    streaming: bool = True
    # To estimate the cost of a stream that ends before the provider has counted its tokens.
    # Characters per token for the prompt, and for the text sent; 2.3 for Vietnamese with
    # diacritics, not checked against a tokenizer (the log compares them with real counts).
    llm_chars_per_token: float = Field(default=2.3, gt=0)
    llm_output_chars_per_token: float = Field(default=2.3, gt=0)
    # Counted output tokens over the tokens of the text sent, because the model also reasons
    # without sending it. 2.63 is the first measurement (28 streamed calls, dev set,
    # 12/2026); the real figure depends on the question and the model, so keep measuring it.
    llm_reasoning_token_factor: float = Field(default=2.63, ge=1)
    # Appends the assistant's name and tone to the prompts.
    persona_dam: bool = False
    # Lets the first planning round reply to small talk and off-topic messages without a
    # search. Needs `agentic` without `planner`.
    offtopic_skip: bool = False
    # Tells the planner what the previous turn was about. Needs `agentic` without `planner`.
    followup_context: bool = False
    # Tells the planner to read an article of the labour code that the user names, and not to
    # for an article of a contract or another document. Needs `agentic` without `planner`.
    # In no profile until it has been tried with the real model.
    user_article_hint: bool = False
    # Offers calc_severance, calc_overtime and calc_leave to the planner. Needs `agentic`.
    calc_tools: bool = False
    # The calculators apply defaults themselves and report what they assumed, and the answer is
    # told to say so. Needs `agentic` without `planner`.
    calc_assumptions: bool = False
    # One extra call for the calculators when a limit ends the search before any ran.
    # Needs `agentic` without `planner`.
    reserve_calc_round: bool = False
    # Search and article reads per question.
    max_search_calls: int = Field(default=3, gt=0)
    # Fetches the articles that those found refer to. Needs `agentic` without `planner`.
    xref_expand: bool = False
    xref_max_per_call: int = Field(default=3, gt=0)
    # A fetched article longer than this is cut to some of its clauses.
    xref_max_chars: int = Field(default=3000, gt=0)
    # Instead of fetching references: search results name them and the planner reads the ones it
    # wants with read_articles. Needs `agentic` without `planner`; not with `xref_expand`.
    xref_agentic: bool = False
    xref_max_links: int = Field(default=4, gt=0)  # references named under each search hit
    agent_max_article_reads: int = Field(default=3, ge=0)  # read_articles calls per question
    # Says that no search is left instead of "cần tra thêm".
    limit_notice: bool = False
    # Sends a citation block marked `unverified` for each cited article that was not read.
    flag_unverified: bool = False
    # Calculator calls, apart from the search calls above.
    agent_max_calc_calls: int = Field(default=2, ge=0)
    agent_search_top_k: int = Field(default=5, gt=0)  # articles per search_law call
    agent_max_refs: int = Field(default=3, ge=0)  # referenced articles per get_article call
    agent_max_planner_tokens: int = Field(default=30_000, gt=0)
    agent_max_seconds: float = Field(default=60.0, gt=0)  # search only, not the answer call
    agent_preview_chars: int = Field(default=1500, gt=0)  # per article, read by the planner
    articles_file: Path = Path("../../data/laws/parsed/articles.jsonl")  # for `refs`
    # Adopted-but-not-yet-effective amendments shown next to the articles they touch. Off by
    # default until the dated (group D) questions show it helps.
    pending_amendments: bool = False
    pending_amendments_file: Path = Path("../../data/laws/notes/pending_amendments.json")

    @model_validator(mode="after")
    def _check_the_public_site_setup(self) -> Self:
        problem = public_site_problem(
            self.site_address,
            self.auth_provider,
            (self.google_redirect_uri, *self.allowed_origins),
        )
        if problem is None and self.trusted_proxy != "none" and not self.trusted_networks:
            problem = TRUSTED_NETWORKS_MISSING.format(proxy=self.trusted_proxy)
        if problem is not None:
            raise ValueError(problem)
        return self

    @model_validator(mode="after")
    def _apply_profile(self) -> Self:
        for name, value in PROFILES[self.profile].items():
            if name not in self.model_fields_set:
                setattr(self, name, value)
        return self
