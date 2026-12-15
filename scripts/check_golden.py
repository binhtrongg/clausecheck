"""Check eval/golden/labels.jsonl against the questions and the parsed law.

Run from the repo root:
    uv run --project apps/api python scripts/check_golden.py [--require-all]

A group with at least one label must be labelled completely. --require-all also
fails on groups not started yet. Exits 1 on any failure.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import unicodedata
from collections import Counter
from pathlib import Path

from golden_freeze import check_freeze
from golden_models import (
    ARTICLES_FILE,
    GOLDEN_DIR,
    PENDING_FILE,
    ROOT,
    Article,
    ArticleRef,
    Evidence,
    Label,
    PendingFile,
    Question,
    read_jsonl,
)
from golden_roles import check_roles_file

LINKS = ("http://", "https://")
# Prose files may name the source_url field, data files may not contain it at all.
FORBIDDEN_IN_DATA_FILES = ("source_url", *LINKS)
DATA_SUFFIXES = {".json", ".jsonl"}
ATTACHMENTS_DIR_NAME = "attachments"


def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())


def segment_text(article: Article, ref: ArticleRef) -> str | None:
    """Text of the referenced article, clause or point; None if it does not exist."""
    point = ref.point if isinstance(ref, Evidence) else None
    if ref.clause is None:
        if point is not None:
            return None
        parts = [article.text]
        for clause in article.clauses:
            parts += [clause.text, *(p.text for p in clause.points)]
        return " ".join(parts)
    found = next((c for c in article.clauses if c.clause_no == str(ref.clause)), None)
    if found is None:
        return None
    if point is None:
        return " ".join([found.text, *(p.text for p in found.points)])
    return next((p.text for p in found.points if p.letter == point), None)


def check_references(label: Label, articles: dict[int, Article]) -> list[str]:
    failures = []
    seen_expected: set[tuple[int, int | str | None]] = set()
    for ref in label.expected_articles:
        key = (ref.article, ref.clause)
        if key in seen_expected:
            failures.append(
                f"{label.id}: duplicate expected_article {ref.article} clause {ref.clause}"
            )
        seen_expected.add(key)
    for ref in [*label.expected_articles, *label.evidence]:
        article = articles.get(ref.article)
        text = segment_text(article, ref) if article else None
        where = f"{label.id}: article {ref.article} clause {ref.clause}"
        if text is None:
            failures.append(f"{where} does not exist")
        elif isinstance(ref, Evidence):
            quote = normalize(ref.text)
            if not quote or quote not in normalize(text):
                failures.append(f"{where}: evidence is not verbatim")
    return failures


def run_calc(calc_ref: str, root: Path) -> object:
    """calc_ref is '<repo path of a self-contained module>:<zero-argument function>'."""
    file_name, _, function_name = calc_ref.partition(":")
    path = root / file_name
    spec = importlib.util.spec_from_file_location(f"golden_calc_{path.stem}", path)
    if spec is None or spec.loader is None or not path.is_file():
        raise ValueError(f"cannot load {file_name}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    function = getattr(module, function_name, None)
    if not callable(function):
        raise ValueError(f"no function {function_name} in {file_name}")
    result: object = function()
    return result


def check_calculation(label: Label, group: str, root: Path = ROOT) -> list[str]:
    has_value = label.answer_value is not None
    # A question lacking data has nothing to compute.
    required = group == "B" and label.expected_behavior != "clarify"
    if not required and not has_value and label.calc_ref is None:
        return []
    value, tolerance = label.answer_value, label.answer_tolerance
    if value is None or tolerance is None or label.calc_ref is None or label.answer_unit is None:
        return [f"{label.id}: needs answer_value, answer_unit, answer_tolerance and calc_ref"]
    try:
        result = run_calc(label.calc_ref, root)
    except ValueError as error:
        return [f"{label.id}: {error}"]
    if not isinstance(result, int) or not tolerance.accepts(value, result):
        return [f"{label.id}: calc gives {result}, label says {value}"]
    return []


def check_coverage(
    labels: list[Label], questions: dict[str, Question], require_all: bool
) -> list[str]:
    counts = Counter(label.id for label in labels)
    failures = [f"{i}: duplicate label" for i, n in counts.items() if n > 1]
    for label_id in counts:
        question = questions.get(label_id)
        if question is None or question.status != "keep":
            failures.append(f"{label_id}: label without a kept question")
    started = {questions[i].group for i in counts if i in questions}
    for question in questions.values():
        wanted = require_all or question.group in started
        expected = wanted and question.status == "keep" and not question.awaits_document
        if expected and question.id not in counts:
            failures.append(f"{question.id}: kept question without a label")
    return failures


def check_clarify(label: Label, group: str) -> list[str]:
    """A calculation question lacking data is judged on key_points, not on a number."""
    if group != "B" or label.expected_behavior != "clarify":
        return []
    failures = []
    if label.answer_value is not None:
        failures.append(f"{label.id}: clarify label must not have answer_value")
    if "no_money_amount" not in label.behavior_checks:
        failures.append(f"{label.id}: clarify label needs the no_money_amount check")
    if not label.key_points:
        failures.append(f"{label.id}: clarify label must list the data to ask for")
    return failures


def check_key_points(label: Label) -> list[str]:
    if any(point.required for point in label.key_points):
        return []
    return [f"{label.id}: no required key point"]


def check_verification(label: Label) -> list[str]:
    if label.verified and not (label.verified_by or "").strip():
        return [f"{label.id}: verified without verified_by"]
    return []


def check_question_fields(path: Path) -> list[str]:
    """Verification lives in labels.jsonl only, so that two sources cannot disagree."""
    rows: list[dict[str, object]] = [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    return [
        f"{row.get('id')}: 'verified' belongs in labels.jsonl" for row in rows if "verified" in row
    ]


def check_pending_ref(label: Label, pending_ids: set[str]) -> list[str]:
    if label.pending_ref is None or label.pending_ref in pending_ids:
        return []
    return [f"{label.id}: pending_ref {label.pending_ref} is not in pending_amendments"]


def check_public_files(golden_dir: Path) -> list[str]:
    failures = []
    for path in sorted(p for p in golden_dir.rglob("*") if p.suffix in {*DATA_SUFFIXES, ".md"}):
        is_data = path.suffix in DATA_SUFFIXES or path.parent.name == ATTACHMENTS_DIR_NAME
        needles = FORBIDDEN_IN_DATA_FILES if is_data else LINKS
        text = path.read_text(encoding="utf-8").lower()
        failures += [f"{path.name}: contains {needle}" for needle in needles if needle in text]
    return failures


def check_attachments(question: Question, golden_dir: Path) -> list[str]:
    if question.needs_document and not question.attachments:
        return [f"{question.id}: needs_document without attachments"]
    allowed = (golden_dir / ATTACHMENTS_DIR_NAME).resolve()
    failures = []
    for name in question.attachments:
        path = (golden_dir / name).resolve()
        if not path.is_relative_to(allowed) or not path.is_file():
            failures.append(f"{question.id}: attachment {name} does not exist")
    return failures


def print_statistics(labels: list[Label], questions: dict[str, Question]) -> None:
    kept = Counter(q.group for q in questions.values() if q.status == "keep")
    done = Counter(questions[x.id].group for x in labels if x.id in questions)
    print("labelled/kept by group:", {g: f"{done[g]}/{kept[g]}" for g in sorted(kept)})
    print("by expected_behavior:", dict(Counter(x.expected_behavior for x in labels)))
    print("by confidence:", dict(Counter(x.confidence for x in labels)))
    waiting = [q.id for q in questions.values() if q.status == "keep" and q.awaits_document]
    print("group C awaiting a document:", waiting)
    print("interpretive:", sum(x.interpretive for x in labels))
    print("verified:", sum(x.verified for x in labels), "of", len(labels))


def main() -> int:
    parser = argparse.ArgumentParser(description="Check the golden labels.")
    parser.add_argument("--require-all", action="store_true")
    parser.add_argument(
        "--dir",
        type=Path,
        default=GOLDEN_DIR,
        help="a golden-set directory under the repo, for example eval/golden/heldout_v2",
    )
    args = parser.parse_args()
    require_all = args.require_all
    golden_dir = (ROOT / args.dir).resolve()
    main_set = golden_dir == GOLDEN_DIR.resolve()
    questions = {q.id: q for q in read_jsonl(golden_dir / "questions.jsonl", Question)}
    labels = read_jsonl(golden_dir / "labels.jsonl", Label)
    articles = {a.article_no: a for a in read_jsonl(ARTICLES_FILE, Article)}
    pending = PendingFile.model_validate_json(PENDING_FILE.read_text(encoding="utf-8"))
    pending_ids = {entry.id for entry in pending.pending}
    failures = check_coverage(labels, questions, require_all)
    failures += check_public_files(golden_dir)
    failures += check_question_fields(golden_dir / "questions.jsonl")
    if main_set:
        # The dev roles file describes the main set only.
        failures += check_freeze(golden_dir)
        failures += check_roles_file(golden_dir, questions, labels)
    else:
        failures += check_freeze(
            golden_dir,
            split=golden_dir.name,
            allowed_splits={"", golden_dir.name},
        )
    for question in questions.values():
        failures += check_attachments(question, golden_dir)
    for label in labels:
        failures += check_references(label, articles)
        failures += check_pending_ref(label, pending_ids)
        failures += check_key_points(label)
        failures += check_verification(label)
        if label.id in questions:
            failures += check_calculation(label, questions[label.id].group)
            failures += check_clarify(label, questions[label.id].group)
    for failure in failures:
        print(f"FAIL  {failure}")
    print_statistics(labels, questions)
    print(f"{len(failures)} failure(s)" if failures else "all checks passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
