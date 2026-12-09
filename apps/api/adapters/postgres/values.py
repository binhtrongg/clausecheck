"""Narrow stored strings back to the Literal types of the ports."""

from ports.errors import PortError


def literal[T: str](value: str, allowed: tuple[T, ...]) -> T:
    if value not in allowed:
        raise PortError(f"unexpected stored value {value!r}")
    return value
