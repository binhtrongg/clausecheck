"""Domain errors; the HTTP layer maps them to status codes in one place."""


class ConversationNotFoundError(Exception):
    """Missing, or someone else's: the two look the same to the caller."""


class ConversationBusyError(Exception):
    """A run is already in progress in this conversation."""
