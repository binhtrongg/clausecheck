"""Error types shared by all ports."""


class PortError(Exception):
    """An adapter could not complete the operation."""


class CollectionMismatchError(PortError):
    """The collection exists but has a different dim or embedder_id."""


class BudgetExceededError(Exception):
    """A spending or quota cap was reached; callers must stop, not move on.

    Deliberately not a PortError, so that retry and fallback handlers never catch it.
    """
