"""The saved result of the retrieval-flag measurement, and its tables."""

import math
from collections.abc import Sequence
from datetime import datetime

from pydantic import BaseModel

from eval.metrics.retrieval import GroupScore, Ranking, recall_at_k, reciprocal_rank

KS = (1, 3, 5, 10)


class Variant(BaseModel):
    name: str
    hybrid: bool = False
    rerank: bool = False
    explicit: bool = False
    tokenizer: str = "bigram"

    def settings(self) -> dict[str, object]:
        return {
            "hybrid_search": self.hybrid,
            "rerank": self.rerank,
            "explicit_article_lookup": self.explicit,
            "sparse_tokenizer": self.tokenizer,
        }


class StepLatency(BaseModel):
    step: str
    calls: int
    p50_ms: float
    p95_ms: float

    @classmethod
    def of(cls, step: str, seconds: Sequence[float]) -> "StepLatency":
        """Nearest-rank percentiles."""
        ordered = sorted(seconds)

        def at(share: float) -> float:
            return 1000 * ordered[math.ceil(share * len(ordered)) - 1]

        return cls(step=step, calls=len(ordered), p50_ms=at(0.5), p95_ms=at(0.95))


class ConfigResult(BaseModel):
    variant: Variant
    summary: list[GroupScore]
    rankings: list[Ranking]
    latency: list[StepLatency]
    rerank_fallbacks: int
    api_requests: int
    cost_usd: float
    neurons: float


class FlagsReport(BaseModel):
    kind: str = "retrieval-only"
    split: str = "dev"
    started_at: datetime
    git_commit: str
    embedder: str
    reranker: str
    rerank_candidates: int
    rerank_timeout_s: float
    hybrid_candidates: int
    rrf_k: int
    top_k: int
    naming_an_article: list[str]
    indexing_requests: int
    query_embed_requests: int
    embed_latency: StepLatency
    cost_usd: float
    session_usd: float
    neurons: float
    configs: list[ConfigResult]


def changes(
    before: Sequence[Ranking], after: Sequence[Ranking], k: int | None
) -> tuple[list[str], list[str]]:
    """Ids that got better and worse: recall@k, or the reciprocal rank when k is None."""
    old = {r.id: r for r in before}
    better: list[str] = []
    worse: list[str] = []
    for ranking in after:
        pair = (old[ranking.id], ranking)
        if k is None:
            first, second = (reciprocal_rank(r.expected, r.ranked) for r in pair)
        else:
            first, second = (recall_at_k(r.expected, r.ranked, k) for r in pair)
        if first is None or second is None or math.isclose(first, second):
            continue
        (better if second > first else worse).append(ranking.id)
    return better, worse


def _overall(config: ConfigResult) -> list[str]:
    score = config.summary[-1]
    cells = [f"{score.recall[k]:.3f}" for k in KS]
    core = f"{score.core_recall[5]:.3f}" if score.core_recall else "n/a"
    return [config.variant.name, *cells, core, f"{score.mrr or 0.0:.3f}"]


def _row(cells: Sequence[str]) -> str:
    return "| " + " | ".join(cells) + " |"


def _table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    return [_row(header), _row(["---"] * len(header)), *map(_row, rows), ""]


def _groups(report: FlagsReport) -> list[str]:
    names = [score.group for score in report.configs[0].summary]
    counts = {s.group: s.scored for s in report.configs[0].summary}
    lines: list[str] = []
    for k in (5, 10):
        lines += [f"## Recall@{k} theo nhóm", ""]
        rows = [
            [c.variant.name] + [f"{s.recall[k]:.3f}" if s.recall else "n/a" for s in c.summary]
            for c in report.configs
        ]
        lines += _table(["cấu hình", *(f"{n} (n={counts[n]})" for n in names)], rows)
    return lines


def _changes(report: FlagsReport) -> list[str]:
    base = report.configs[0]
    rows = []
    for config in report.configs[1:]:
        for k in (*KS, None):
            better, worse = changes(base.rankings, config.rankings, k)
            metric = "thứ hạng đầu (MRR)" if k is None else f"recall@{k}"
            rows.append(
                [
                    config.variant.name,
                    metric,
                    f"{len(better)}: {', '.join(better)}",
                    f"{len(worse)}: {', '.join(worse)}",
                ]
            )
    title = [f"## Câu tốt lên / tệ đi so với {base.variant.name}", ""]
    return title + _table(["cấu hình", "chỉ số", "tốt lên", "tệ đi"], rows)


def _costs(report: FlagsReport) -> list[str]:
    steps = ["vector", "bm25", "rerank", "retrieval", "total"]
    rows = []
    for config in report.configs:
        found = {s.step: s for s in config.latency}
        cells = [
            f"{found[s].p50_ms:.1f} / {found[s].p95_ms:.1f}" if s in found else "-" for s in steps
        ]
        rows.append(
            [
                config.variant.name,
                *cells,
                str(config.api_requests),
                str(config.rerank_fallbacks),
                f"{config.cost_usd:.6f}",
            ]
        )
    embed = report.embed_latency
    return [
        "## Độ trễ (ms, p50 / p95), lời gọi và chi phí",
        "",
        f"Embed một câu hỏi: p50 {embed.p50_ms:.0f}, p95 {embed.p95_ms:.0f} ms "
        f"({report.query_embed_requests} lời gọi, dùng chung cho mọi cấu hình); đánh chỉ mục "
        f"{report.indexing_requests} lời gọi. `vector` là kho trong bộ nhớ, không phải Qdrant. "
        "`total` = embed + retrieval.",
        "",
        *_table(
            ["cấu hình", *steps, "lời gọi rerank", "lần fallback", "USD"],
            rows,
        ),
        f"Tổng lần chạy: {report.cost_usd:.6f} USD (giá niêm yết), {report.neurons:.1f} neurons; "
        f"cộng dồn của việc đo này: {report.session_usd:.6f} USD.",
        "",
    ]


def render(report: FlagsReport) -> str:
    questions = len(report.configs[0].rankings)
    scored = report.configs[0].summary[-1].scored
    lines = [
        "# Đo truy hồi các cờ hybrid, rerank, explicit lookup (tập dev)",
        "",
        "Chỉ đo truy hồi: không sinh câu trả lời, không chạy judge, không đọc tập test.",
        "",
        f"Commit `{report.git_commit}`, {report.started_at:%Y-%m-%d %H:%M} UTC. Embedder "
        f"`{report.embedder}`, reranker `{report.reranker}`. {scored}/{questions} câu có điều "
        f"nhãn. Rerank {report.rerank_candidates} điều (timeout {report.rerank_timeout_s:g} s); "
        f"mỗi nhánh hybrid {report.hybrid_candidates} điều, RRF k={report.rrf_k}. Câu hỏi nêu "
        f"số điều: {len(report.naming_an_article)} "
        f"({', '.join(report.naming_an_article) or 'không có'}).",
        "",
        "## Cả tập",
        "",
        *_table(
            ["cấu hình", *(f"recall@{k}" for k in KS), "core@5", "MRR@10"],
            [_overall(c) for c in report.configs],
        ),
    ]
    return "\n".join(lines + _groups(report) + _changes(report) + _costs(report))
