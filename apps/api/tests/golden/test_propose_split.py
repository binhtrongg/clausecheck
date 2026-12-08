import pytest
from golden_models import (
    AffectedArticle,
    ArticleRef,
    Label,
    PendingFile,
    PendingLaw,
    Question,
    SplitOverrides,
)
from propose_split import clusters, may_enter_test, missing_minimums, propose

NO_PENDING = PendingFile(pending=[])
NO_OVERRIDES = SplitOverrides()
Item = tuple[Question, Label]


def make_item(number: int, verified: bool = False, messy: bool = False) -> tuple[Question, Label]:
    question = Question(id=f"q{number}", group="A", status="keep", question="?", messy=messy)
    label = Label(
        id=question.id,
        expected_behavior="answer",
        expected_articles=[ArticleRef(article=112)],
        key_points=[],
        must_not_say=[],
        evidence=[],
        answer_value=None,
        answer_unit=None,
        answer_tolerance=None,
        calc_ref=None,
        pending_ref=None,
        confidence="medium",
        reviewer_notes="",
        verified=verified,
        interpretive=True,
    )
    return question, label


def planned(pool: list[Item], overrides: SplitOverrides = NO_OVERRIDES) -> set[str]:
    split = propose(pool, NO_PENDING, overrides)
    return {*split["test"], *split["test_pending_verification"]}


def test_adding_or_removing_questions_never_moves_the_others() -> None:
    pool = [make_item(n) for n in range(60)]
    whole = planned(pool)
    assert 12 <= len(whole) <= 36
    kept = pool[10:] + [make_item(n) for n in range(60, 70)]
    assert planned(kept) & {q.id for q, _ in pool} == whole & {q.id for q, _ in pool[10:]}
    assert planned(list(reversed(pool))) == whole


def test_only_verified_labels_enter_the_test_set() -> None:
    pool = [make_item(n, verified=n == 0) for n in range(3)]
    split = propose(pool, NO_PENDING, SplitOverrides(test=["q0", "q1"], dev=["q2"]))
    assert split == {"dev": ["q2"], "test": ["q0"], "test_pending_verification": ["q1"]}


def test_missing_minimums_are_reported() -> None:
    pool = [make_item(n, messy=n < 2) for n in range(4)]
    assert missing_minimums(pool, {"q0", "q1"})["messy"] == 1


def test_pending_change_waits_for_the_official_text() -> None:
    label = make_item(1)[1].model_copy(
        update={"expected_behavior": "warn_pending_change", "pending_ref": "p1"}
    )
    for verified in (False, True):
        article = AffectedArticle(article_no=112, verified=verified)
        pending = PendingFile(pending=[PendingLaw(id="p1", affected_articles=[article])])
        assert may_enter_test(label, pending) is verified


def test_documents_and_declared_clusters_stay_on_one_side() -> None:
    files = {0: ["a"], 1: ["a", "b"], 2: ["b"]}
    pool = [make_item(n) for n in range(6)]
    for number, names in files.items():
        pool[number] = in_group(pool[number], "A", names)
    declared = [["q3", "q4"]]
    assert sorted(len(unit) for unit in clusters(pool, declared)) == [1, 2, 3]
    chosen = planned(pool, SplitOverrides(clusters=declared, dev=["q0", "q1", "q2"]))
    assert not {"q0", "q1", "q2"} & chosen
    assert {"q3", "q4"} <= chosen or not {"q3", "q4"} & chosen


def test_override_picks_the_group_and_may_not_split_a_cluster() -> None:
    files = ["a", "a", "b", "c", "d"]
    pool = [in_group(make_item(n), "C", [name]) for n, name in enumerate(files)]
    chosen = SplitOverrides(test_groups={"C": ["q0", "q1", "q2", "q3"]})
    assert planned(pool, chosen) == {"q0", "q1", "q2", "q3"}
    for ids, message in ((["q0", "q2", "q3"], "split the cluster"), (["q9"], "not selected")):
        with pytest.raises(ValueError, match=message):
            planned(pool, SplitOverrides(test_groups={"C": ids}))


def in_group(item: tuple[Question, Label], group: str, files: list[str]) -> tuple[Question, Label]:
    question, label = item
    return question.model_copy(update={"group": group, "attachments": files}), label


def test_group_c_test_set_needs_three_documents() -> None:
    pool = [in_group(make_item(n), "C", [name]) for n, name in enumerate("abcde")]
    with pytest.raises(ValueError, match="needs 3"):
        propose(pool, NO_PENDING, SplitOverrides(test_groups={"C": ["q0", "q1"]}))
