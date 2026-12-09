"""Who is calling: a signed-in user or a guest. Other modules know nothing of cookies."""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class Subject:
    id: str
    kind: Literal["guest", "user"]
    name: str | None = None
    email: str | None = None
