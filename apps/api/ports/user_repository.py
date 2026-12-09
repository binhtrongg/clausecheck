"""UserRepository port: accounts known by their Google subject."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True)
class User:
    id: str
    google_sub: str
    created_at: datetime


class UserRepository(Protocol):
    async def get_or_create(self, google_sub: str, now: datetime) -> User: ...

    async def get(self, user_id: str) -> User | None: ...
