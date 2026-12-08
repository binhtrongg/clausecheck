"""Offline: add the articles referenced by the dense top 5 and measure what that recovers.

From apps/api (PYTHONPATH=.:../..):
    uv run python -m eval.runners.ref_expansion OUT DENSE OTHER...
DENSE and OTHER are retrieval reports; OTHER only decides which misses every setup shares.
No model is called.
"""

import argparse
from collections.abc import Mapping, Sequence
from pathlib import Path
from statistics import mean

from pydantic import BaseModel

from eval.metrics.retrieval import Ranking, recall_at_k, summarize
from eval.runners.compare import rankings
from eval.runners.report import Report

ARTICLES_FILE = Path(__file__).resolve().parents[2] / "data/laws/parsed/articles.jsonl"
SEEDS = 5
KS = (5, 10, 20)
# Most articles added per question; None shows the ceiling of one-hop expansion.
CAPS: tuple[int | None, ...] = (3, 5, None)
MAIN_CAP = 5
# Rough families by place in the Code, to see what kind of article keeps being missed.
FAMILIES = (
    ("hợp đồng (giao kết)", range(13, 28)),
    ("chấm dứt", range(34, 49)),
    ("lương", range(90, 105)),
    ("giải quyết tranh chấp", range(179, 198)),
)


class _Article(BaseModel):
    article_no: int
    article_title: str
    refs: list[int]


def family(article_no: int) -> str:
    return next((name for name, numbers in FAMILIES if article_no in numbers), "khác")


def added_refs(
    ranked: Sequence[int], refs: Mapping[int, Sequence[int]], cap: int | None
) -> list[int]:
    """Articles cited by the top ones and not among them, best citing article first."""
    seeds = list(ranked[:SEEDS])
    found = dict.fromkeys(no for seed in seeds for no in refs.get(seed, ()) if no not in seeds)
    return list(found)[:cap]


def expanded(ranked: Sequence[int], added: Sequence[int]) -> list[int]:
    """The top ones, then the added articles, then the rest of the dense ranking."""
    head = [*ranked[:SEEDS], *added]
    return head + [no for no in ranked[SEEDS:] if no not in head]


def _recall_table(dense: Sequence[Ranking], refs: Mapping[int, Sequence[int]]) -> list[str]:
    lines = ["## Recall full / core", "", "| Cấu hình | Nhóm | 5 | 10 | 20 |"]
    lines.append("|---" * 5 + "|")
    setups = [("dense", list(dense))]
    for cap in CAPS:
        runs = [
            r.model_copy(update={"ranked": expanded(r.ranked, added_refs(r.ranked, refs, cap))})
            for r in dense
        ]
        setups.append((f"refs, thêm ≤ {cap or 'tất cả'}", runs))
    for name, runs in setups:
        for score in summarize(runs, KS):
            cells = [f"{score.recall[k]:.3f} / {score.core_recall[k]:.3f}" for k in KS]
            lines.append(f"| {name} | {score.group} | " + " | ".join(cells) + " |")
    return [*lines, ""]


def _context_table(dense: Sequence[Ranking], refs: Mapping[int, Sequence[int]]) -> list[str]:
    """Recall of the whole context, against dense given exactly as many articles."""
    scored = [r for r in dense if r.expected]
    lines = ["## Cả ngữ cảnh, so cùng số điều", ""]
    lines += ["| Thêm | Số điều TB (min–max) | recall refs | recall dense cùng số điều |"]
    lines.append("|---" * 4 + "|")
    for cap in CAPS:
        sizes = [len(r.ranked[:SEEDS]) + len(added_refs(r.ranked, refs, cap)) for r in dense]
        mine, same_size = [], []
        for r in scored:
            added = added_refs(r.ranked, refs, cap)
            size = SEEDS + len(added)
            mine.append(recall_at_k(r.expected, expanded(r.ranked, added), size) or 0.0)
            same_size.append(recall_at_k(r.expected, r.ranked, size) or 0.0)
        lines.append(
            f"| ≤ {cap or 'tất cả'} | {mean(sizes):.1f} ({min(sizes)}–{max(sizes)}) "
            f"| {mean(mine):.3f} | {mean(same_size):.3f} |"
        )
    return [*lines, ""]


def _questions(dense: Sequence[Ranking], refs: Mapping[int, Sequence[int]]) -> list[str]:
    lines = [f"## Từng câu (thêm ≤ {MAIN_CAP}), so với dense top 5", ""]
    lines += ["| Câu | Số điều thêm | Lấy lại được | Vẫn hụt |", "|---|---|---|---|"]
    better: list[str] = []
    same: list[str] = []
    ahead: list[str] = []
    behind: list[str] = []
    for r in dense:
        if not r.expected:
            continue
        added = added_refs(r.ranked, refs, MAIN_CAP)
        missed = set(r.expected) - set(r.ranked[:SEEDS])
        recovered = sorted(missed & set(added))
        (better if recovered else same).append(r.id)
        wanted, size = set(r.expected), SEEDS + len(added)
        gap = len(wanted & set(expanded(r.ranked, added)[:size])) - len(
            wanted & set(r.ranked[:size])
        )
        if gap:
            (ahead if gap > 0 else behind).append(r.id)
        if missed:
            still = ", ".join(map(str, sorted(missed - set(added)))) or "—"
            got = ", ".join(map(str, recovered)) or "—"
            lines.append(f"| {r.id} | {len(added)} | {got} | {still} |")
    summary = f"Tốt lên {len(better)}: {', '.join(better)}. Giữ nguyên {len(same)}. Tệ đi 0 "
    fair = (
        f"So với dense lấy **cùng số điều**: hơn ở {len(ahead)} câu ({', '.join(ahead) or '—'}), "
        f"kém ở {len(behind)} câu ({', '.join(behind) or '—'})."
    )
    return [*lines, "", summary + "(chỉ thêm điều, không bỏ điều nào).", "", fair, ""]


def _shared_misses(
    setups: Sequence[Sequence[Ranking]],
    refs: Mapping[int, Sequence[int]],
    titles: Mapping[int, str],
) -> list[str]:
    """Labelled articles outside the top 5 of every setup and outside the expanded context."""
    lines = ["## Hụt ở mọi cấu hình (top 5 của cả năm, và cả khi kéo refs)", ""]
    lines += ["| Câu | Điều | Tên điều | Nhóm điều |", "|---|---|---|---|"]
    counts: dict[str, int] = {}
    for index, r in enumerate(setups[0]):
        found = set(added_refs(r.ranked, refs, MAIN_CAP))
        for setup in setups:
            found |= set(setup[index].ranked[:SEEDS])
        for no in sorted(set(r.expected) - found):
            counts[family(no)] = counts.get(family(no), 0) + 1
            lines.append(f"| {r.id} | {no} | {titles[no]} | {family(no)} |")
    lines += ["", "| Nhóm điều | Số lượt hụt |", "|---|---|"]
    lines += [f"| {name} | {n} |" for name, n in sorted(counts.items(), key=lambda x: -x[1])]
    return [*lines, ""]


def render(reports: Sequence[Report], articles_file: Path = ARTICLES_FILE) -> str:
    lines = articles_file.read_text(encoding="utf-8").splitlines()
    articles = [_Article.model_validate_json(line) for line in lines if line.strip()]
    refs = {a.article_no: a.refs for a in articles}
    titles = {a.article_no: a.article_title for a in articles}
    setups = [rankings(report) for report in reports]
    page = ["# Kéo điều được dẫn chiếu từ dense top 5 (độ sâu 1), tập dev", ""]
    page += _recall_table(setups[0], refs) + _context_table(setups[0], refs)
    page += _questions(setups[0], refs) + _shared_misses(setups, refs, titles)
    return "\n".join(page)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("dense", type=Path)
    parser.add_argument("others", type=Path, nargs="*")
    args = parser.parse_args()
    reports = [
        Report.model_validate_json(path.read_text(encoding="utf-8"))
        for path in [args.dense, *args.others]
    ]
    page = render(reports)
    args.out.write_text(page, encoding="utf-8")
    print(page)


if __name__ == "__main__":
    main()
