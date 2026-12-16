"""Which judge graded, and the rules that keep two judges' numbers apart."""

import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict

from adapters.providers.chat_completions import is_local
from app.config import Settings

_UNSAFE = re.compile(r"[^A-Za-z0-9.]+")


class JudgeRefused(Exception):
    """The run would put numbers of different judges together, or regrade a frozen set."""


@dataclass(frozen=True)
class JudgeIdentity:
    provider: str
    model: str

    @property
    def id(self) -> str:
        return f"{self.provider}/{self.model}"

    @property
    def slug(self) -> str:
        return _UNSAFE.sub("_", self.id).strip("_")


# The judge of every number published so far.
BASELINE = JudgeIdentity("cerebras", "gpt-oss-120b")
# The profile measured on the test split; `shipping_v2 profile` does not match.
FROZEN_AGENT_PREFIX = "shipping profile"


def judge_identity(settings: Settings) -> JudgeIdentity:
    if settings.judge_provider != "openai_compatible":
        return JudgeIdentity("cerebras", settings.judge_model)
    url = settings.judge_base_url
    # A local address says nothing about the model and is left out of reports.
    host = "local" if is_local(url) else urlsplit(url).hostname
    return JudgeIdentity(f"openai_compatible@{host}", settings.judge_model)


def judge_dir(base: Path, judge: JudgeIdentity) -> Path:
    """`base` for the baseline judge, a sibling (still named `*-judge`) for any other."""
    if judge == BASELINE:
        return base
    return base.with_name(f"{base.name.removesuffix('-judge')}-{judge.slug}-judge")


def file_suffix(judge: JudgeIdentity) -> str:
    """Keeps another judge's files from overwriting the baseline's."""
    return "" if judge == BASELINE else f".{judge.slug}"


class _GradedBy(BaseModel):
    model_config = ConfigDict(extra="ignore")
    provider: str
    model: str


def graded_by(path: Path) -> set[JudgeIdentity]:
    if not path.exists():
        return set()
    lines = path.read_text(encoding="utf-8").splitlines()
    rows = [_GradedBy.model_validate_json(line) for line in lines if line.strip()]
    return {JudgeIdentity(row.provider, row.model) for row in rows}


def ensure_same_judge(path: Path, judge: JudgeIdentity) -> None:
    if others := graded_by(path) - {judge}:
        names = ", ".join(sorted(other.id for other in others))
        raise JudgeRefused(f"{path} holds results of {names}: not mixed with {judge.id}")


def ensure_single_judge(directory: Path, judge: JudgeIdentity) -> None:
    for path in sorted(directory.glob("*.jsonl")):
        ensure_same_judge(path, judge)


def check_frozen(judge: JudgeIdentity, split: str, agent: str | None, *, allow: bool) -> str | None:
    """Refuse to regrade a frozen set with another judge; return the warning when allowed."""
    frozen = split in {"test", "heldout_v2"} or (agent or "").startswith(FROZEN_AGENT_PREFIX)
    if not frozen or judge == BASELINE:
        return None
    what = (
        "tập test"
        if split == "test"
        else ("tập held-out v2" if split == "heldout_v2" else "bản đo shipping v1")
    )
    if not allow:
        raise JudgeRefused(
            f"{what} đã đóng băng và được chấm bằng {BASELINE.id}; muốn chấm bằng {judge.id} "
            "thì thêm --allow-new-judge (kết quả không so sánh được với báo cáo cũ)"
        )
    return (
        f"Cảnh báo: {what} được chấm lại bằng {judge.id}. Kết quả KHÔNG so sánh được với báo cáo "
        f"cũ chấm bằng {BASELINE.id}."
    )
