"""Propose a stable, seeded dev/test split of the selected questions.

Reads questions, labels, selection_proposal.json, split_overrides.json and
pending_amendments.json; prints the proposal and writes nothing. The applied split
is the "split" field of questions.jsonl.

- A cluster stays on one side: questions sharing an attachment, and the clusters
  listed in split_overrides.json.
- A cluster is planned for test when hash(seed, cluster key) falls below the test
  share. Adding or removing other questions never moves it.
- split_overrides.json takes precedence: pinned ids, and whole groups picked by hand.
- The planned group C test set must use enough different documents.
- Minimum behaviours and tags are reported, not forced.
- Only verified labels enter "test"; the rest of the plan is listed in
  "test_pending_verification".

    uv run --project apps/api python scripts/propose_split.py
"""

from __future__ import annotations

import hashlib
import json

from golden_models import (
    GOLDEN_DIR,
    PENDING_FILE,
    Label,
    PendingFile,
    Question,
    Selection,
    SplitOverrides,
    read_jsonl,
)

SEED = 20261209
TEST_SHARE = 0.4
MINIMUM_TEST_DOCUMENTS = 3
TEST_MINIMUM = {"clarify": 1, "out_of_corpus": 1, "adjacent": 1, "mixed": 2, "messy": 3}
Item = tuple[Question, Label]


def traits(question: Question, label: Label) -> set[str]:
    tags = {"messy": question.messy, "mixed": question.mixed, "adjacent": question.adjacent}
    return {label.expected_behavior, *(name for name, present in tags.items() if present)}


def may_enter_test(label: Label, pending: PendingFile) -> bool:
    """A pending-change answer needs the amendment checked against the official text."""
    if label.expected_behavior != "warn_pending_change":
        return True
    verified = {
        article.article_no
        for law in pending.pending
        if law.id == label.pending_ref
        for article in law.affected_articles
        if article.verified
    }
    return all(ref.article in verified for ref in label.expected_articles)


def clusters(pool: list[Item], declared: list[list[str]]) -> list[list[Item]]:
    """Group questions that share an attachment or a declared cluster."""
    grouped: list[tuple[set[str], list[Item]]] = []
    for item in sorted(pool, key=lambda x: x[0].id):
        question = item[0]
        keys = set(question.attachments)
        keys |= {f"cluster:{min(ids)}" for ids in declared if question.id in ids}
        members = [item]
        for other in [g for g in grouped if g[0] & keys]:
            grouped.remove(other)
            keys |= other[0]
            members += other[1]
        grouped.append((keys, members))
    return [members for _, members in grouped]


def cluster_key(unit: list[Item], declared: list[list[str]]) -> str:
    """A name that does not depend on which members happen to be selected."""
    members = {question.id for question, _ in unit}
    for ids in declared:
        if members & set(ids):
            return min(ids)
    files = sorted(name for question, _ in unit for name in question.attachments)
    return files[0] if files else min(members)


def hashed_into_test(key: str) -> bool:
    digest = hashlib.sha256(f"{SEED}:{key}".encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2**64 < TEST_SHARE


def pinned_side(unit: list[Item], overrides: SplitOverrides) -> bool | None:
    """True for test, False for dev, None when no override applies to the cluster."""
    members = {question.id for question, _ in unit}
    sides = set()
    if members & set(overrides.test):
        sides.add(True)
    if members & set(overrides.dev):
        sides.add(False)
    for group, ids in overrides.test_groups.items():
        in_group = {question.id for question, _ in unit if question.group == group}
        sides |= {identifier in ids for identifier in in_group}
    if len(sides) > 1:
        raise ValueError(f"overrides split the cluster {sorted(members)}")
    return sides.pop() if sides else None


def check_override_ids(pool: list[Item], overrides: SplitOverrides) -> None:
    selected = {question.id for question, _ in pool}
    pinned = {*overrides.test, *overrides.dev}
    for ids in overrides.test_groups.values():
        pinned |= set(ids)
    if unknown := pinned - selected:
        raise ValueError(f"override ids not selected: {sorted(unknown)}")


def plan_test(pool: list[Item], eligible: set[str], overrides: SplitOverrides) -> set[str]:
    check_override_ids(pool, overrides)
    planned: set[str] = set()
    for unit in clusters(pool, overrides.clusters):
        members = {question.id for question, _ in unit}
        pinned = pinned_side(unit, overrides)
        if pinned and not members <= eligible:
            raise ValueError(f"pinned to test but not eligible: {sorted(members)}")
        if pinned is None:
            key = cluster_key(unit, overrides.clusters)
            pinned = members <= eligible and hashed_into_test(key)
        if pinned:
            planned |= members
    return planned


def check_test_documents(pool: list[Item], planned: set[str]) -> None:
    if not any(question.group == "C" for question, _ in pool):
        return
    documents = {
        name for q, _ in pool if q.group == "C" and q.id in planned for name in q.attachments
    }
    if len(documents) < MINIMUM_TEST_DOCUMENTS:
        raise ValueError(
            f"group C test set uses {len(documents)} document(s), needs {MINIMUM_TEST_DOCUMENTS}"
        )


def propose(
    pool: list[Item], pending: PendingFile, overrides: SplitOverrides
) -> dict[str, list[str]]:
    eligible = {q.id for q, label in pool if may_enter_test(label, pending)}
    planned = plan_test(pool, eligible, overrides)
    check_test_documents(pool, planned)
    verified = {q.id for q, label in pool if label.verified}
    return {
        "dev": sorted(q.id for q, _ in pool if q.id not in planned),
        "test": sorted(planned & verified),
        "test_pending_verification": sorted(planned - verified),
    }


def missing_minimums(pool: list[Item], test_ids: set[str]) -> dict[str, int]:
    found = [traits(q, label) for q, label in pool if q.id in test_ids]
    short = {t: n - sum(t in x for x in found) for t, n in TEST_MINIMUM.items()}
    return {trait: count for trait, count in short.items() if count > 0}


def main() -> None:
    questions = {q.id: q for q in read_jsonl(GOLDEN_DIR / "questions.jsonl", Question)}
    labels = {x.id: x for x in read_jsonl(GOLDEN_DIR / "labels.jsonl", Label)}
    selection_text = (GOLDEN_DIR / "selection_proposal.json").read_text(encoding="utf-8")
    selection = Selection.model_validate_json(selection_text)
    pool = [(questions[s.id], labels[s.id]) for s in selection.selected]
    pending = PendingFile.model_validate_json(PENDING_FILE.read_text(encoding="utf-8"))
    overrides_text = (GOLDEN_DIR / "split_overrides.json").read_text(encoding="utf-8")
    split = propose(pool, pending, SplitOverrides.model_validate_json(overrides_text))
    planned = {*split["test"], *split["test_pending_verification"]}
    proposal = {
        "status": "proposed",
        "seed": SEED,
        "test_share": TEST_SHARE,
        "test_minimum": TEST_MINIMUM,
        "missing_in_planned_test": missing_minimums(pool, planned),
        "missing_in_verified_test": missing_minimums(pool, set(split["test"])),
        **split,
    }
    print(json.dumps(proposal, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
