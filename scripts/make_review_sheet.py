"""Write eval/golden/review_sheet.md from labels.jsonl, one table per group.

Run from the repo root:
    uv run --project apps/api python scripts/make_review_sheet.py
"""

from __future__ import annotations

from golden_models import (
    GOLDEN_DIR,
    ArticleRef,
    Evidence,
    KeyPoint,
    Label,
    Question,
    read_jsonl,
)

MAX_EVIDENCE_CHARS = 300
COLUMNS = (
    "id",
    "câu hỏi",
    "hành vi",
    "điều luật",
    "key_points",
    "must_not_say",
    "evidence",
    "ghi chú",
)


def cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def article_name(ref: ArticleRef) -> str:
    return f"Đ{ref.article}" + (f" k{ref.clause}" if ref.clause is not None else "")


def point_text(point: KeyPoint) -> str:
    return ("" if point.required else "(bonus) ") + cell(point.text)


def evidence_text(evidence: Evidence) -> str:
    quote = " ".join(evidence.text.split())
    if len(quote) > MAX_EVIDENCE_CHARS:
        quote = quote[: MAX_EVIDENCE_CHARS - 1] + "…"
    point = f" điểm {evidence.point}" if evidence.point else ""
    return f"**{article_name(evidence)}{point}:** {cell(quote)}"


def numbered(texts: list[str]) -> str:
    return "<br>".join(f"{n}. {text}" for n, text in enumerate(texts, 1))


def row(label: Label, question: Question) -> str:
    behavior = f"{label.expected_behavior} ({label.confidence})"
    if label.answer_value is not None:
        behavior += f"<br>**{label.answer_value:,} {label.answer_unit}**".replace(",", ".")
    cells = [
        label.id,
        cell(question.question),
        behavior,
        ", ".join(article_name(ref) for ref in label.expected_articles),
        numbered([point_text(p) for p in label.key_points]),
        numbered([cell(text) for text in label.must_not_say]),
        "<br>".join(evidence_text(e) for e in label.evidence),
        cell(label.reviewer_notes),
    ]
    return "| " + " | ".join(cells) + " |"


def main() -> None:
    questions = {q.id: q for q in read_jsonl(GOLDEN_DIR / "questions.jsonl", Question)}
    labels = read_jsonl(GOLDEN_DIR / "labels.jsonl", Label)
    lines = ["# Bảng duyệt nhãn", "", "Tạo tự động từ `labels.jsonl`, không sửa tay."]
    for group in sorted({questions[x.id].group for x in labels}):
        lines += ["", f"## Nhóm {group}", ""]
        lines += ["| " + " | ".join(COLUMNS) + " |", "|---" * len(COLUMNS) + "|"]
        lines += [row(x, questions[x.id]) for x in labels if questions[x.id].group == group]
    (GOLDEN_DIR / "review_sheet.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
