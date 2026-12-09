"""Fake guards for tests: one that lets everything through, and one with a fixed decision."""

from ports.input_guard import GuardDecision, GuardSource, PlaceholderMap


class AllowAllGuard:
    async def check(self, text: str, source: GuardSource, session: PlaceholderMap) -> GuardDecision:
        return GuardDecision("allow", text)

    def mask(self, text: str, session: PlaceholderMap) -> str:
        return text


class FixedGuard(AllowAllGuard):
    """Returns the same decision for every text, whatever the text says."""

    def __init__(self, decision: GuardDecision) -> None:
        self._decision = decision

    async def check(self, text: str, source: GuardSource, session: PlaceholderMap) -> GuardDecision:
        return self._decision
