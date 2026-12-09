"""The two pure steps of naming: the temporary title and the cleaning of a generated one."""

import pytest

from app.conversation.title import clean_generated_title, temporary_title

LIMIT = 40


def test_a_short_question_is_the_title_as_it_is() -> None:
    assert temporary_title("Thử việc tối đa bao lâu?", LIMIT) == "Thử việc tối đa bao lâu?"


def test_a_question_of_exactly_the_limit_is_not_cut() -> None:
    question = "a" * LIMIT
    assert temporary_title(question, LIMIT) == question


def test_a_long_question_is_cut_at_a_word_with_an_ellipsis() -> None:
    question = "Tôi làm việc được ba năm và công ty cho tôi nghỉ việc không báo trước"
    title = temporary_title(question, LIMIT)
    assert title == "Tôi làm việc được ba năm và công ty cho…"
    assert title.endswith("…") and len(title.removesuffix("…")) <= LIMIT
    # The words that remain are whole words of the question.
    assert question.startswith(title.removesuffix("…"))


def test_a_cut_that_falls_on_a_space_keeps_the_last_whole_word() -> None:
    question = ("a" * 39) + " bbbb"
    assert temporary_title(question, LIMIT) == ("a" * 39) + "…"


def test_line_breaks_and_runs_of_spaces_become_single_spaces() -> None:
    assert temporary_title("Dòng một\n\n  dòng\thai", LIMIT) == "Dòng một dòng hai"


def test_a_single_word_longer_than_the_limit_is_cut_in_the_word() -> None:
    assert temporary_title("x" * 100, LIMIT) == ("x" * LIMIT) + "…"


def test_a_question_that_already_ends_in_an_ellipsis_is_not_marked_as_cut() -> None:
    assert temporary_title("Còn nữa…", LIMIT) == "Còn nữa…"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ('"Trợ cấp mất việc làm"', "Trợ cấp mất việc làm"),
        ("“Nghỉ phép năm”", "Nghỉ phép năm"),
        ("Trợ cấp\nthôi việc", "Trợ cấp thôi việc"),
        ("Thử việc.", "Thử việc"),
        ("  Lương làm thêm giờ  ", "Lương làm thêm giờ"),
        ("'''", ""),
        ("\n\n", ""),
        ("", ""),
    ],
)
def test_a_generated_title_loses_quotes_line_breaks_and_the_final_stop(
    raw: str, expected: str
) -> None:
    assert clean_generated_title(raw, 60) == expected


def test_a_generated_title_is_cut_to_the_limit() -> None:
    assert len(clean_generated_title("a" * 100, 60)) == 60
