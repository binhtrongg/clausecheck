"""Tables comparing agentic variants with dense retrieval and with each other. No model calls.

Conditions are named in report files: `dense`, a variant such as `plan-v0` or `plan-v2-cap4`,
and `<variant>_n`, dense retrieval with as many articles as that variant. The first comparison
named plan-v1 `agentic` and `dense_n`.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from statistics import mean, median

from agent.prompts import REFUSAL_PREFIX
from eval.metrics.retrieval import recall_at_k
from eval.runners.oracle_score import Scored, verdict_on
from eval.runners.ref_expansion import ARTICLES_FILE, SEEDS, added_refs, expanded
from eval.runners.report import AnswerRecord, QuestionResult, Report, SearchRecord
from retrieval.catalog import load_refs

KS = (5, 10, 20)
REF_CAPS = (3, 5)
RENAMED = {"agentic": "plan-v1", "dense_n": "plan-v1_n"}


@dataclass(frozen=True)
class ConditionRun:
    condition: str
    report: Report
    scores: Mapping[str, Scored]


Runs = Mapping[str, Sequence[ConditionRun]]


def _mean(values: Sequence[float]) -> float:
    return mean(values) if values else float("nan")


def _answers(run: ConditionRun) -> dict[str, AnswerRecord]:
    return {r.id: r.answer for r in run.report.results if r.answer}


def _all_answers(runs: Sequence[ConditionRun]) -> list[AnswerRecord]:
    return [a for run in runs for a in _answers(run).values()]


def _same_size(condition: str) -> bool:
    return condition.endswith("_n")


def _title(condition: str) -> str:
    if _same_size(condition):
        return f"dense cùng số điều với {condition.removesuffix('_n')}"
    return "dense top 5" if condition == "dense" else condition


def _row(cells: Sequence[str]) -> str:
    return "| " + " | ".join(cells) + " |"


def _table(title: str, head: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    lines = [f"## {title}", "", _row(head), "|---" * len(head) + "|"]
    return [*lines, *map(_row, rows), ""]


@dataclass(frozen=True)
class _Found:
    """What one retrieval setup puts forward for one question."""

    ranked: Sequence[int]
    context: Sequence[int]


def _found(run: ConditionRun) -> dict[str, _Found]:
    return {
        r.id: _Found(r.answer.context if _same_size(run.condition) else r.ranked, r.answer.context)
        for r in run.report.results
        if r.answer
    }


def _with_refs(dense: Report, cap: int) -> dict[str, _Found]:
    refs = load_refs(ARTICLES_FILE)
    found = {}
    for r in dense.results:
        added = added_refs(r.ranked, refs, cap)
        order = expanded(r.ranked, added)
        found[r.id] = _Found(order, order[: SEEDS + len(added)])
    return found


def _recall(
    setups: Sequence[Mapping[str, _Found]],
    labels: Mapping[str, QuestionResult],
    pick: Callable[[QuestionResult], list[int]],
    k: int | None,
) -> float:
    """Mean over runs and questions; k=None scores the whole context."""
    values = []
    for setup in setups:
        for i, found in setup.items():
            ranked = found.context if k is None else found.ranked
            value = recall_at_k(pick(labels[i]), ranked, k or len(ranked))
            if value is not None:
                values.append(value)
    return _mean(values)


def _retrieval(runs: Runs, labels: Mapping[str, QuestionResult]) -> list[str]:
    dense = runs["dense"][0]
    setups = {"dense": [_found(dense)]}
    setups |= {f"dense + refs ≤ {cap}": [_with_refs(dense.report, cap)] for cap in REF_CAPS}
    setups |= {name: [_found(r) for r in found] for name, found in runs.items() if name != "dense"}
    rows = []
    for name, found in setups.items():
        cells = []
        for k in (*KS, None):
            full = _recall(found, labels, lambda r: r.expected, k)
            core = _recall(found, labels, lambda r: r.core, k)
            skipped = _same_size(name) and k is not None
            cells.append("—" if skipped else f"{full:.3f} / {core:.3f}")
        size = _mean([len(f.context) for setup in found for f in setup.values()])
        rows.append([_title(name), *cells, f"{size:.1f}"])
    head = ["Cấu hình", *(f"@{k}" for k in KS), "cả ngữ cảnh", "số điều TB"]
    return _table("Truy hồi (full / core)", head, rows)


def _answer_table(runs: Runs, title: str, ids: Sequence[str]) -> list[str]:
    rows = []
    for name, found in runs.items():
        per_run: list[list[str]] = [[], [], [], []]
        for run in found:
            scores = [run.scores[i] for i in ids]
            answers = _answers(run)
            refused = sum(answers[i].text.lstrip().startswith(REFUSAL_PREFIX) for i in ids)
            per_run[0].append(f"{_mean([s.soft for s in scores]):.3f}")
            per_run[1].append(str(sum(s.behavior_ok for s in scores)))
            per_run[2].append(str(refused))
            per_run[3].append(str(sum(s.violations for s in scores)))
        mean_soft = _mean([run.scores[i].soft for run in found for i in ids])
        rows.append([_title(name), f"{mean_soft:.3f}", *("; ".join(v) for v in per_run)])
    head = ["Điều kiện", "điểm mềm TB", "từng lượt", "behavior_ok", "Không đủ căn cứ", "vi phạm"]
    return _table(f"Câu trả lời: {title} (n={len(ids)})", head, rows)


def from_memory(search: SearchRecord, refs: Mapping[int, Sequence[int]]) -> tuple[int, int]:
    """get_article calls, and how many read an article no earlier result showed or cited."""
    seen: set[int] = set()
    calls = unseen = 0
    for call in search.tool_calls:
        if call.name == "get_article":
            calls += 1
            number = int(call.argument)
            cited = any(number in refs.get(no, ()) for no in seen)
            unseen += number not in seen and not cited
        seen |= set(call.articles)
    return calls, unseen


def _cost(runs: Runs, usd: Callable[[int, int], float]) -> list[str]:
    refs = load_refs(ARTICLES_FILE)
    rows = []
    for name, found in runs.items():
        answers = _all_answers(found)
        searches = [a.search for a in answers if a.search]
        seconds = [a.seconds or 0.0 for a in answers]
        agent = ["—"] * 3
        if searches:
            reads = [from_memory(s, refs) for s in searches]
            capped = sum(s.search_limit_reached or s.stop_reason == "tool_limit" for s in searches)
            agent = [
                f"{_mean([len(s.tool_calls) for s in searches]):.2f}",
                f"{capped}/{len(searches)} ({capped / len(searches):.0%})",
                f"{sum(u for _, u in reads)}/{sum(c for c, _ in reads)}",
            ]
        tokens_in = _mean([a.input_tokens for a in answers])
        tokens_out = _mean([a.output_tokens for a in answers])
        rows.append(
            [
                _title(name),
                *agent,
                f"{tokens_in:.0f} / {tokens_out:.0f}",
                f"{1000 * _mean([usd(a.input_tokens, a.output_tokens) for a in answers]):.2f}",
                f"{median(seconds):.1f} / {max(seconds):.1f}",
                str(sum(a.attempts > 1 for a in answers)),
            ]
        )
    head = [
        "Điều kiện",
        "gọi công cụ",
        "chạm trần",
        "get_article tự nhớ",
        "token vào / ra",
        "USD / 1000 câu",
        "giây (trung vị / max)",
        "câu phải chạy lại",
    ]
    return _table("Công cụ, token, chi phí (giá ngoài giờ cao điểm), độ trễ", head, rows)


def _by_question(values: Sequence[Mapping[str, float]]) -> dict[str, float]:
    """Average over the runs, for questions every run has."""
    shared = set.intersection(*(set(v) for v in values))
    return {i: mean(v[i] for v in values) for i in sorted(shared)}


def _context_recall(run: ConditionRun, labels: Mapping[str, QuestionResult]) -> dict[str, float]:
    return {
        i: recall_at_k(labels[i].expected, f.context, len(f.context)) or 0.0
        for i, f in _found(run).items()
    }


def _changes(runs: Runs, labels: Mapping[str, QuestionResult]) -> list[str]:
    """Question by question, each variant against dense, its control and plan-v1."""
    recall = {n: _by_question([_context_recall(r, labels) for r in f]) for n, f in runs.items()}
    soft = {
        n: _by_question([{i: s.soft for i, s in r.scores.items()} for r in f])
        for n, f in runs.items()
    }
    rows = []
    for name in (n for n in runs if n != "dense" and not _same_size(n)):
        bases = ["dense", f"{name}_n", "plan-v1" if "cap" not in name else name.split("-cap")[0]]
        for base in (b for b in bases if b in runs and b != name):
            for metric, values in (("recall", recall), ("điểm mềm", soft)):
                ids: dict[str, list[str]] = {"better": [], "same": [], "worse": []}
                for i, after in values[name].items():
                    if i in values[base]:
                        ids[verdict_on(values[base][i], after)].append(i)
                rows.append(
                    [
                        name,
                        _title(base),
                        metric,
                        f"{len(ids['better'])}: {', '.join(ids['better'])}",
                        str(len(ids["same"])),
                        f"{len(ids['worse'])}: {', '.join(ids['worse'])}",
                    ]
                )
    head = ["Biến thể", "so với", "chỉ số", "tốt lên", "giữ nguyên", "tệ đi"]
    return _table("Từng câu (trung bình 2 lượt)", head, rows)


def _still_missing(runs: Runs, labels: Mapping[str, QuestionResult]) -> list[str]:
    rows = []
    for name, found in runs.items():
        if name == "dense" or _same_size(name):
            continue
        both: list[str] = []
        once: list[str] = []
        for i, label in labels.items():
            missed = [set(label.expected) - set(f[i].context) for f in map(_found, found) if i in f]
            always = set.intersection(*missed)
            for target, numbers in ((both, always), (once, set.union(*missed) - always)):
                if numbers:
                    target.append(f"{i} ({', '.join(map(str, sorted(numbers)))})")
        rows.append([name, "; ".join(both) or "—", "; ".join(once) or "—"])
    head = ["Biến thể", "hụt ở cả hai lượt", "hụt ở một lượt"]
    return _table("Điều nhãn còn hụt", head, rows)


def render(all_runs: Sequence[ConditionRun], usd: Callable[[int, int], float], footer: str) -> str:
    runs: dict[str, list[ConditionRun]] = {}
    for run in all_runs:
        runs.setdefault(RENAMED.get(run.condition, run.condition), []).append(
            ConditionRun(RENAMED.get(run.condition, run.condition), run.report, run.scores)
        )
    runs = {name: runs[name] for name in sorted(runs, key=lambda n: (n != "dense", n))}
    labels = {r.id: r for r in runs["dense"][0].report.results}
    # Only questions judged in every run of every condition, so the means are comparable.
    judged = set.intersection(*(set(r.scores) for found in runs.values() for r in found))
    attached = {i for i, a in _answers(runs["dense"][0]).items() if a.attachment_ignored}
    common = [i for i in labels if i in judged]
    plain = [i for i in common if labels[i].group != "D" and i not in attached]
    page = ["# Agentic search trên tập dev", ""]
    page += _retrieval(runs, labels)
    page += _answer_table(runs, "câu chấm được ở mọi lượt", common)
    page += _answer_table(runs, "bỏ đính kèm và nhóm D", plain)
    page += _cost(runs, usd) + _changes(runs, labels) + _still_missing(runs, labels)
    return "\n".join([*page, footer, ""])
