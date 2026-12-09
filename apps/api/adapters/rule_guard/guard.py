"""The rule-based InputGuard (DESIGN section 10.1): limits, injection patterns, masking."""

import re
from dataclasses import dataclass

from adapters.rule_guard.injection import find_injection
from adapters.rule_guard.pii import mask_pii
from adapters.rule_guard.text import fold, strip_hidden
from ports.input_guard import GuardDecision, GuardFlag, GuardSource, PlaceholderMap

RULE_TOO_LONG = "question_too_long"
RULE_HIDDEN = "hidden_chars"
RULE_BASE64 = "base64_blob"
PII_PREFIX = "pii_"


@dataclass(frozen=True)
class GuardSettings:
    # Limits, injection patterns and hidden characters: the part behind the `input_guard` flag.
    enforce_rules: bool
    # Masking of personal data: the part behind the `pii_masking` flag.
    mask_pii: bool
    max_question_chars: int
    base64_min_chars: int


class RuleInputGuard:
    def __init__(self, settings: GuardSettings) -> None:
        self._settings = settings
        self._base64 = re.compile(rf"[A-Za-z0-9+/]{{{settings.base64_min_chars},}}={{0,2}}")

    async def check(self, text: str, source: GuardSource, session: PlaceholderMap) -> GuardDecision:
        flags: list[GuardFlag] = []
        cleaned = text
        hidden = 0
        if self._settings.enforce_rules:
            cleaned, hidden = strip_hidden(text)
            if hidden:
                flags.append(GuardFlag(RULE_HIDDEN, hidden))
            if self._blocked(cleaned, source, flags):
                return GuardDecision("block", "", tuple(flags))
        masked = cleaned
        changed = hidden > 0
        if self._settings.mask_pii:
            masked, counts = mask_pii(cleaned, session)
            flags += [GuardFlag(PII_PREFIX + kind.lower(), n) for kind, n in counts.items()]
            changed = changed or bool(counts)
        return GuardDecision("mask" if changed else "allow", masked, tuple(flags))

    def mask(self, text: str, session: PlaceholderMap) -> str:
        if not self._settings.mask_pii:
            return text
        return mask_pii(text, session)[0]

    def _blocked(self, text: str, source: GuardSource, flags: list[GuardFlag]) -> bool:
        """Add the rules that fired to `flags`; True when one of them blocks."""
        blocked = False
        if source == "question" and len(text) > self._settings.max_question_chars:
            flags.append(GuardFlag(RULE_TOO_LONG, 1))
            blocked = True
        for hit in find_injection(fold(text), source):
            flags.append(GuardFlag(hit.code, hit.count))
            blocked = blocked or hit.blocks
        blobs = len(self._base64.findall(text))
        if blobs:
            flags.append(GuardFlag(RULE_BASE64, blobs))
        return blocked
