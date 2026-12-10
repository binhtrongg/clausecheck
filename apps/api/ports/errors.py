"""Error types shared by all ports."""


class PortError(Exception):
    """An adapter could not complete the operation."""

    # Whether trying again can help; the chat run reports it to the client.
    retryable = True


class ProviderBusyError(PortError):
    """The provider could not serve the call right now; the same call may succeed later."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        # Seconds the provider asked to wait, when it said.
        self.retry_after = retry_after


class RateLimitedError(ProviderBusyError):
    """A request or quota limit of the provider was reached."""


class OutputTruncatedError(PortError):
    """The model stopped at its output limit, so what it wrote is not whole."""


class VectorStoreError(PortError):
    """The vector store failed. The text is fixed per reason so that no internal detail leaks."""

    messages = {
        "unreachable": "Không kết nối được kho vector.",
        "timeout": "Kho vector không trả lời kịp.",
        "index_missing": "Chỉ mục điều luật chưa được nạp.",
        "failed": "Kho vector gặp lỗi.",
    }

    def __init__(self, reason: str) -> None:
        super().__init__(self.messages[reason])
        self.reason = reason


class IndexMissingError(VectorStoreError):
    """The law index does not exist: retrying cannot help until it is loaded."""

    retryable = False

    def __init__(self) -> None:
        super().__init__("index_missing")


class CollectionMismatchError(PortError):
    """The collection exists but has a different dim or embedder_id."""


class BudgetExceededError(Exception):
    """A spending or quota cap was reached; callers must stop, not move on.

    Deliberately not a PortError, so that retry and fallback handlers never catch it.
    """
