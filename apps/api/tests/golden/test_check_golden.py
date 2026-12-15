from pathlib import Path

import pytest
from check_golden import (
    check_attachments,
    check_calculation,
    check_clarify,
    check_coverage,
    check_key_points,
    check_pending_ref,
    check_public_files,
    check_question_fields,
    check_references,
)
from golden_grading import states_money_amount
from golden_models import (
    Article,
    ArticleRef,
    Clause,
    Evidence,
    KeyPoint,
    Label,
    Point,
    Question,
    Tolerance,
)

ARTICLE = Article(
    article_no=1,
    text="",
    clauses=[Clause(clause_no="1", text="Mức như sau:", points=[Point(letter="a", text="150%;")])],
)


def make_label(label_id: str = "q1", quote: str = "150%;", clause: int = 1) -> Label:
    return Label(
        id=label_id,
        expected_behavior="answer",
        expected_articles=[],
        key_points=[],
        must_not_say=[],
        evidence=[Evidence(article=1, clause=clause, point="a", text=quote)],
        answer_value=None,
        answer_unit=None,
        answer_tolerance=None,
        calc_ref=None,
        pending_ref=None,
        confidence="high",
        reviewer_notes="",
        verified=False,
        interpretive=False,
    )


def make_question(question_id: str, group: str = "A") -> Question:
    return Question.model_validate(
        {"id": question_id, "group": group, "status": "keep", "question": "?"}
    )


def test_evidence_must_be_verbatim_in_the_referenced_point() -> None:
    assert check_references(make_label(), {1: ARTICLE}) == []
    assert check_references(make_label(quote="200%;"), {1: ARTICLE})
    assert check_references(make_label(clause=2), {1: ARTICLE})


def test_duplicate_expected_articles_are_rejected() -> None:
    dup = make_label().model_copy(
        update={"expected_articles": [ArticleRef(article=1, clause=1)] * 2}
    )
    assert check_references(dup, {1: ARTICLE}) == ["q1: duplicate expected_article 1 clause 1"]


def test_started_group_must_be_complete() -> None:
    questions = {i: make_question(i) for i in ("q1", "q2")}
    questions["q3"] = make_question("q3", "E")
    assert check_coverage([make_label()], questions, require_all=False) == [
        "q2: kept question without a label"
    ]
    assert len(check_coverage([make_label()], questions, require_all=True)) == 2


def test_calculation_question_needs_a_matching_function() -> None:
    assert check_calculation(make_label(), "B")
    wrong = make_label().model_copy(
        update={
            "answer_value": 1,
            "answer_unit": "ngay",
            "answer_tolerance": Tolerance(type="abs", value=0),
            "calc_ref": "eval/golden/calc/leave.py:q206",
        }
    )
    assert check_calculation(wrong, "B") == ["q1: calc gives 6, label says 1"]
    tolerant = wrong.model_copy(update={"answer_tolerance": Tolerance(type="abs", value=5)})
    assert check_calculation(tolerant, "B") == []


def test_tolerance_is_absolute_or_relative_to_the_expected_value() -> None:
    assert Tolerance(type="abs", value=10).accepts(923_077, 923_072)
    assert not Tolerance(type="abs", value=0).accepts(40, 41)
    assert Tolerance(type="rel", value=0.01).accepts(1000, 1010)
    assert not Tolerance(type="rel", value=0.01).accepts(1000, 1011)


def test_pending_ref_must_name_a_pending_law() -> None:
    label = make_label().model_copy(update={"pending_ref": "1/2000"})
    assert check_pending_ref(label, {"1/2000"}) == []
    assert check_pending_ref(label, set())


def test_clarify_label_needs_the_behaviour_check_and_no_value() -> None:
    label = make_label().model_copy(
        update={
            "expected_behavior": "clarify",
            "key_points": [KeyPoint(text="salary", required=True)],
        }
    )
    assert check_clarify(label, "B") == ["q1: clarify label needs the no_money_amount check"]
    checked = label.model_copy(update={"behavior_checks": ["no_money_amount"]})
    assert check_clarify(checked, "B") == []
    assert check_clarify(checked.model_copy(update={"answer_value": 1}), "B")


@pytest.mark.parametrize(
    "answer",
    [
        "Bạn được 37.500.000 đồng.",
        "Khoảng 15 triệu.",
        "Tầm 7,5tr nhé",
        "Mức 500k",
        "Nhận 12000000 VND",
        "Là 5.000.000đ",
        "Khoảng mười lăm triệu đồng",
        "Tổng cộng 37,500,000",
    ],
)
def test_money_amounts_are_detected(answer: str) -> None:
    assert states_money_amount(answer)


@pytest.mark.parametrize(
    "answer",
    [
        "Mỗi năm được một nửa tháng tiền lương, bình quân 06 tháng liền kề.",
        "Bạn làm 5 năm, cho mình biết lương bao nhiêu triệu?",
        "Theo Điều 46 Bộ luật 45/2019/QH14, hiệu lực 01/01/2021, điểm đ khoản 1.",
        "Phải đủ 12 tháng trở lên; tính theo tỷ lệ 50% trên 5 trường hợp.",
    ],
)
def test_non_monetary_numbers_are_allowed(answer: str) -> None:
    assert not states_money_amount(answer)


def test_attachment_must_exist_inside_the_attachments_folder(tmp_path: Path) -> None:
    (tmp_path / "attachments").mkdir()
    (tmp_path / "attachments" / "a.md").write_text("x", encoding="utf-8")
    (tmp_path / "secret.md").write_text("x", encoding="utf-8")
    question = make_question("q1", "C")
    found = question.model_copy(update={"attachments": ["attachments/a.md"]})
    assert check_attachments(found, tmp_path) == []
    for name in ("attachments/missing.md", "attachments/../secret.md"):
        assert check_attachments(question.model_copy(update={"attachments": [name]}), tmp_path)
    assert check_attachments(question.model_copy(update={"needs_document": True}), tmp_path)


def test_links_are_rejected_everywhere_and_source_url_in_data_files(tmp_path: Path) -> None:
    (tmp_path / "attachments").mkdir()
    (tmp_path / "README.md").write_text("no source_url allowed", encoding="utf-8")
    assert check_public_files(tmp_path) == []
    (tmp_path / "attachments" / "a.md").write_text("source_url", encoding="utf-8")
    (tmp_path / "notes.md").write_text("https://example.com", encoding="utf-8")
    assert len(check_public_files(tmp_path)) == 2


def test_group_c_without_a_document_does_not_need_a_label() -> None:
    questions = {"q1": make_question("q1", "C")}
    assert check_coverage([], questions, require_all=True) == []


def test_a_label_needs_at_least_one_required_key_point() -> None:
    label = make_label()
    core = label.model_copy(update={"key_points": [KeyPoint(text="a", required=True)]})
    bonus = label.model_copy(update={"key_points": [KeyPoint(text="a", required=False)]})
    assert check_key_points(core) == []
    assert check_key_points(bonus)
    assert check_key_points(label)


def test_questions_may_not_carry_a_verified_field(tmp_path: Path) -> None:
    path = tmp_path / "questions.jsonl"
    path.write_text('{"id": "q1"}\n', encoding="utf-8")
    assert check_question_fields(path) == []
    path.write_text('{"id": "q1", "verified": false}\n', encoding="utf-8")
    assert check_question_fields(path) == ["q1: 'verified' belongs in labels.jsonl"]
