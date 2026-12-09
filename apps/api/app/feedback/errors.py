"""Domain error of feedback; the HTTP layer maps it to 404."""


class RunNotFoundError(Exception):
    """No such run, or it belongs to someone else: the two look the same to the caller."""
