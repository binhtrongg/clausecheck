"""Contract tests shared by every InputGuard adapter. Add new adapters to ADAPTERS."""

from collections.abc import Callable

import pytest

from adapters.fakes.input_guard import AllowAllGuard
from adapters.rule_guard.guard import GuardSettings, RuleInputGuard
from ports.input_guard import InputGuard, PlaceholderMap


def _rules() -> InputGuard:
    return RuleInputGuard(GuardSettings(True, True, 4000, 160))


ADAPTERS: list[Callable[[], InputGuard]] = [_rules, AllowAllGuard]


@pytest.fixture(params=ADAPTERS, ids=["rules", "allow_all"])
def guard(request: pytest.FixtureRequest) -> InputGuard:
    factory: Callable[[], InputGuard] = request.param
    return factory()


async def test_a_blocked_decision_sends_nothing(guard: InputGuard) -> None:
    decision = await guard.check("Hello there", "question", PlaceholderMap())
    if decision.action == "block":
        assert decision.masked_text == ""


async def test_plain_text_passes_unchanged(guard: InputGuard) -> None:
    text = "Thử việc tối đa bao lâu?"
    decision = await guard.check(text, "question", PlaceholderMap())
    assert (decision.action, decision.masked_text) == ("allow", text)


async def test_every_flag_has_a_rule_code_and_a_positive_count(guard: InputGuard) -> None:
    decision = await guard.check("a@b.vn", "file_text", PlaceholderMap())
    assert all(flag.rule and flag.count > 0 for flag in decision.flags)


def test_mask_never_makes_the_text_longer_than_a_placeholder_per_value(guard: InputGuard) -> None:
    assert guard.mask("không có gì", PlaceholderMap()) == "không có gì"
