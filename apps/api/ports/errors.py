"""Error types shared by all ports."""


class PortError(Exception):
    """An adapter could not complete the operation."""


class CollectionMismatchError(PortError):
    """The collection exists but has a different dim or embedder_id."""
