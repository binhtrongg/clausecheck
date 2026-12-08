"""The roles file may only describe labelled articles of dev questions."""

from golden_models import ArticleRef, Label, Question
from golden_roles import ArticleRole, check_roles


def _question(question_id: str, split: str) -> Question:
    return Question.model_validate(
        {"id": question_id, "group": "A", "status": "keep", "question": "?", "split": split}
    )


def _label(label_id: str, articles: list[int]) -> Label:
    return Label(
        id=label_id,
        expected_behavior="answer",
        expected_articles=[ArticleRef(article=no) for no in articles],
        key_points=[],
        must_not_say=[],
        evidence=[],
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


def _role(question_id: str, article: int, role: str = "core") -> ArticleRole:
    return ArticleRole.model_validate(
        {
            "question_id": question_id,
            "article": article,
            "role": role,
            "reason": "r",
            "reviewed": False,
        }
    )


QUESTIONS = {"d": _question("d", "dev"), "t": _question("t", "test")}
LABELS = [_label("d", [1, 2]), _label("t", [3])]


def test_complete_dev_roles_pass() -> None:
    roles = [_role("d", 1), _role("d", 2, "supporting")]
    assert check_roles(roles, QUESTIONS, LABELS) == []


def test_test_questions_and_unlabelled_articles_are_rejected() -> None:
    roles = [_role("d", 1), _role("d", 2), _role("t", 3), _role("d", 9)]
    assert check_roles(roles, QUESTIONS, LABELS) == [
        "d: role for article 9, which has no label for it",
        "t: role for article 3, which is not a dev question",
    ]


def test_missing_duplicate_and_all_supporting_roles_are_rejected() -> None:
    roles = [_role("d", 1, "supporting"), _role("d", 1, "supporting")]
    assert check_roles(roles, QUESTIONS, LABELS) == [
        "d: article 1 has several roles",
        "d: article 2 has no role",
        "d: no core article",
    ]
