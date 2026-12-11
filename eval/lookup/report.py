"""The saved lookup measurement and its tables."""

from collections.abc import Sequence

from pydantic import BaseModel

from eval.metrics.retrieval import GroupScore
from eval.runners.retrieval_flags_report import (
    KS,
    ConfigResult,
    FlagsReport,
    StepLatency,
    changes,
)

# The depth at which a configuration is said to rescue or lose an article.
RESCUE_K = 5


class ClauseHits(BaseModel):
    variant: str
    k: int
    asked: int
    found: int
    # Among articles split by clause, where finding the article is not finding the clause.
    split_asked: int
    split_found: int

    @classmethod
    def of(cls, variant: str, k: int, hits: Sequence[tuple[bool, bool]]) -> "ClauseHits":
        """`hits` holds (clause found, its article is split) per question."""
        split = [found for found, is_split in hits if is_split]
        return cls(
            variant=variant,
            k=k,
            asked=len(hits),
            found=sum(found for found, _ in hits),
            split_asked=len(split),
            split_found=sum(split),
        )


class LookupReport(BaseModel):
    kind: str = "retrieval-only, synthetic lookup set"
    seed: int
    flags: FlagsReport
    # Scores by how the question was made, per configuration.
    kinds: dict[str, list[GroupScore]]
    clauses: list[ClauseHits]
    article_of: dict[str, int]
    # Only the calls that reached the provider, not scores read from the cache.
    rerank_calls: StepLatency | None = None


def _table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    lines = [header, ["---"] * len(header), *rows]
    return [*("| " + " | ".join(cells) + " |" for cells in lines), ""]


def _scores(title: str, found: dict[str, list[GroupScore]]) -> list[str]:
    lines: list[str] = []
    groups = [score.group for score in next(iter(found.values()))]
    for position, group in enumerate(groups):
        first = next(iter(found.values()))[position]
        rows = [
            [name, *(f"{s[position].recall[k]:.3f}" for k in KS), f"{s[position].mrr or 0:.3f}"]
            for name, s in found.items()
        ]
        lines += [f"### {title} {group} (n={first.scored})", ""]
        lines += _table(["cấu hình", *(f"recall@{k}" for k in KS), "MRR@10"], rows)
    return lines


def _clauses(report: LookupReport) -> list[str]:
    by_name: dict[str, dict[int, ClauseHits]] = {}
    for hit in report.clauses:
        by_name.setdefault(hit.variant, {})[hit.k] = hit
    some = next(iter(by_name.values()))[KS[0]]
    rows = [
        [
            name,
            *(f"{hits[k].found / hits[k].asked:.3f}" for k in KS),
            *(f"{hits[k].split_found / max(hits[k].split_asked, 1):.3f}" for k in KS),
        ]
        for name, hits in by_name.items()
    ]
    header = ["cấu hình", *(f"@{k}" for k in KS), *(f"tách @{k}" for k in KS)]
    return [
        "## Khoản được hỏi nằm trong top k",
        "",
        f"{some.asked} câu nêu khoản; {some.split_asked} câu thuộc điều bị tách theo khoản "
        "(cột `tách`). Điều không tách là một chunk chứa mọi khoản, nên cứ tìm ra điều là có.",
        "",
        *_table(header, rows),
    ]


def _articles(report: LookupReport, ids: Sequence[str]) -> str:
    kinds = {kind: sum(i.startswith(f"{kind}-") for i in ids) for kind in "abc"}
    numbers = sorted({report.article_of[i] for i in ids})
    split = ", ".join(f"{kind}: {count}" for kind, count in kinds.items())
    return f"{len(ids)} câu ({split}); điều {', '.join(map(str, numbers)) or 'không có'}"


def _rescues(report: LookupReport) -> list[str]:
    base: ConfigResult = report.flags.configs[0]
    lines = [f"## Cứu được và làm mất so với {base.variant.name} (recall@{RESCUE_K})", ""]
    for config in report.flags.configs[1:]:
        better, worse = changes(base.rankings, config.rankings, RESCUE_K)
        lines += [
            f"- **{config.variant.name}**",
            f"  - cứu: {_articles(report, better)}",
            f"  - mất: {_articles(report, worse)}",
        ]
    return [*lines, ""]


def _costs(report: LookupReport) -> list[str]:
    flags = report.flags
    steps = ["vector", "bm25", "retrieval"]
    rows = []
    for config in flags.configs:
        found = {s.step: s for s in config.latency}
        cells = [
            f"{found[s].p50_ms:.1f} / {found[s].p95_ms:.1f}" if s in found else "-" for s in steps
        ]
        rows.append(
            [config.variant.name, *cells, str(config.api_requests), str(config.rerank_fallbacks)]
        )
    embed, rerank = flags.embed_latency, report.rerank_calls
    reranked = (
        f"Rerank (chỉ lời gọi thật, n={rerank.calls}): p50 {rerank.p50_ms:.0f}, p95 "
        f"{rerank.p95_ms:.0f} ms."
        if rerank
        else "Rerank: mọi điểm lấy từ cache."
    )
    return [
        "## Độ trễ (ms, p50 / p95), lời gọi và chi phí",
        "",
        f"Embed câu hỏi: p50 {embed.p50_ms:.0f}, p95 {embed.p95_ms:.0f} ms "
        f"({flags.query_embed_requests} lời gọi). {reranked} Cột retrieval của cấu hình rerank "
        "dùng lại điểm đã cache nên không phải độ trễ thật. `vector` là kho trong bộ nhớ.",
        "",
        *_table(["cấu hình", *steps, "lời gọi API", "fallback"], rows),
        f"Lần chạy này: {flags.cost_usd:.4f} USD (giá niêm yết), {flags.neurons:.0f} neurons. "
        f"Cộng dồn của bộ lookup (cả diễn đạt lại): {flags.session_usd:.4f} USD.",
        "",
    ]


def render(report: LookupReport) -> str:
    flags = report.flags
    by_type = {c.variant.name: c.summary for c in flags.configs}
    lines = [
        "# Đo truy hồi trên bộ câu hỏi tra cứu tổng hợp",
        "",
        "Chỉ đo truy hồi. Câu hỏi sinh từ chính điều luật nên trùng từ vựng với đáp án, thiên "
        "lợi cho BM25 và cho tra số điều: **không so số này với tập dev tình huống**.",
        "",
        f"Commit `{flags.git_commit}`, {flags.started_at:%Y-%m-%d %H:%M} UTC, seed "
        f"{report.seed}. Embedder `{flags.embedder}`, reranker `{flags.reranker}`, rerank "
        f"{flags.rerank_candidates} điều.",
        "",
        "## Theo loại (a: số điều, b: tiêu đề và thuật ngữ, c: diễn đạt lại)",
        "",
        *_scores("Loại", by_type),
        "## Theo cách sinh",
        "",
        *_scores("Kiểu", report.kinds),
    ]
    return "\n".join(lines + _clauses(report) + _rescues(report) + _costs(report))
