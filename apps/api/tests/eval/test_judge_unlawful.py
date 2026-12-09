"""The judge tells the two refusals apart without changing the prompt of any other case."""

from eval.judge.rubric import SYSTEM_PROMPT, system_prompt

from ports.judge import Behavior, JudgeCase, RubricPoint


def case(behavior: Behavior) -> JudgeCase:
    return JudgeCase(
        question="q",
        expected_behavior=behavior,
        key_points=[RubricPoint("một", True)],
        must_not_say=[],
        answer="a",
        citations=[],
        cited_articles=[],
    )


def test_the_calibrated_prompt_is_untouched_for_every_other_behavior() -> None:
    for behavior in ("answer", "refuse_out_of_scope", "partial_answer", "clarify"):
        assert system_prompt(case(behavior)) is SYSTEM_PROMPT


def test_an_unlawful_case_gets_its_definition_and_the_rest_unchanged() -> None:
    prompt = system_prompt(case("refuse_unlawful"))
    assert "- refuse_unlawful:" in prompt and "trái pháp luật" in prompt
    assert "không đủ căn cứ" in prompt  # says that this refusal is the wrong one here
    removed = prompt.replace(prompt[prompt.index("- refuse_unlawful:") :].split("\n\n")[0], "")
    assert removed.replace("\n\n\n", "\n\n") == SYSTEM_PROMPT
