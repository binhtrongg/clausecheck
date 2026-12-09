"""Build the input guard from settings."""

from adapters.rule_guard.guard import GuardSettings, RuleInputGuard
from app.config import Settings
from ports.input_guard import InputGuard


def build_input_guard(settings: Settings) -> InputGuard | None:
    """The two flags are independent: either one needs the guard, and each turns on its rules."""
    if not (settings.input_guard or settings.pii_masking):
        return None
    return RuleInputGuard(
        GuardSettings(
            enforce_rules=settings.input_guard,
            mask_pii=settings.pii_masking,
            max_question_chars=settings.guard_max_question_chars,
            base64_min_chars=settings.guard_base64_min_chars,
        )
    )
