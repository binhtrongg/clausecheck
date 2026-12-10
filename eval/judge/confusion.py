"""How a new judge agrees with an old one on the same answers. Neither is taken as the truth."""

from collections import Counter
from collections.abc import Mapping, Sequence

from eval.judge.agreement import agreement
from eval.judge.identity import JudgeIdentity
from eval.judge.runs import CATEGORIES, JudgeRecord, labels_of
from ports.judge import JudgeCase

Pair = tuple[JudgeRecord, JudgeRecord, JudgeCase]


def _matrix(old: Sequence[str], new: Sequence[str]) -> list[str]:
    labels = sorted({*old, *new})
    counts = Counter(zip(old, new, strict=True))
    lines = ["| cũ \\ mới | " + " | ".join(labels) + " |", "|---" * (len(labels) + 1) + "|"]
    for row in labels:
        cells = " | ".join(str(counts[row, column]) for column in labels)
        lines.append(f"| {row} | {cells} |")
    return lines


def render(
    pairs: Sequence[Pair],
    judges: tuple[JudgeIdentity, JudgeIdentity],
    excluded: Mapping[str, str],
) -> str:
    old_judge, new_judge = judges
    lines = [
        f"Judge: `{new_judge.id}` so với `{old_judge.id}`",
        "",
        "# Mức đồng thuận giữa hai judge",
        "",
        "Chỉ đo khớp nhau; không bên nào được coi là đáp án đúng.",
        "",
        f"So được {len(pairs)} câu. Không so được {len(excluded)}: "
        f"{', '.join(f'{k} ({v})' for k, v in sorted(excluded.items())) or 'không có'}.",
        "",
    ]
    versions = sorted({o.rubric_version for o, _, _ in pairs})
    new_versions = sorted({n.rubric_version for _, n, _ in pairs})
    if versions != new_versions:
        lines += [f"**Tiêu chí khác nhau: cũ {versions}, mới {new_versions}.**", ""]
    totals: dict[str, tuple[list[str], list[str]]] = {name: ([], []) for name in CATEGORIES}
    for old, new, case in pairs:
        for side, record in enumerate((old, new)):
            for name, values in labels_of(record, len(case.must_not_say)).items():
                totals[name][side].extend(values)
    lines += ["| Loại | Số mục | Tỉ lệ khớp | Cohen's kappa |", "|---|---|---|---|"]
    measured = {name: sides for name, sides in totals.items() if sides[0]}
    for name, (first, second) in measured.items():
        score = agreement(first, second)
        kappa = "không xác định" if score.kappa is None else f"{score.kappa:.2f}"
        lines.append(f"| {name} | {score.items} | {score.raw:.2f} | {kappa} |")
    for name, (first, second) in measured.items():
        lines += ["", f"## Ma trận nhầm: {name}", "", *_matrix(first, second)]
    return "\n".join([*lines, ""])
