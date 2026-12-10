"""Settings of the eval judge; part of `app.config.Settings`."""

from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings


class JudgeSettings(BaseSettings):
    # A different model family from the generator, as DESIGN section 9 requires.
    judge_provider: Literal["none", "cerebras", "openai_compatible"] = "none"
    judge_base_url: str = "https://api.cerebras.ai/v1"
    judge_model: str = "gpt-oss-120b"
    judge_usd_per_mtok_input: float = 0.35
    judge_usd_per_mtok_output: float = 0.75
    # Includes the judge's reasoning tokens. 3000 cut two replies short (q061, q306: reasoning
    # used it all), so 6000; the judge prompt (judge-v2) is not changed by this.
    judge_max_output_tokens: int = Field(default=6000, gt=0)
    judge_min_interval_s: float = 12.5  # the trial tier allows 5 requests a minute
    max_judge_usd: float = 0.1  # for all judge work, kept in its own ledger
    judge_ledger_file: Path | None = Path("../../data/cache/judge_usage.json")
    # "openai_compatible" is any chat/completions endpoint. It needs judge_base_url and
    # judge_model given outright; the key is optional (a local endpoint may need none).
    judge_api_key: SecretStr | None = None
    judge_timeout_s: float = Field(default=300.0, gt=0)
    # The resumable run (`eval.runners.judge_run`).
    judge_concurrency: int = Field(default=2, gt=0)
    judge_run_interval_s: float = Field(default=1.0, ge=0)  # between the starts of two calls
    judge_max_retries: int = Field(default=5, ge=0)  # per sample, on 429 or a passing fault
    judge_backoff_s: float = Field(default=5.0, gt=0)
    judge_max_backoff_s: float = Field(default=300.0, gt=0)
    judge_quota_streak: int = Field(default=10, gt=0)  # rate-limited samples in a row
    judge_quota_pause_s: float = Field(default=900.0, gt=0)
    # Only for the dry-run time estimate, until a run has measured it: an assumption.
    judge_assumed_call_s: float = Field(default=20.0, gt=0)

    @model_validator(mode="after")
    def _endpoint_is_named(self) -> Self:
        if self.judge_provider != "openai_compatible":
            return self
        missing = sorted({"judge_base_url", "judge_model"} - self.model_fields_set)
        if missing:
            names = ", ".join(f"CLAUSECHECK_{name.upper()}" for name in missing)
            raise ValueError(f"judge_provider=openai_compatible needs {names}")
        return self
