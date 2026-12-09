"""In-memory conversations."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime

from ports.conversation_repository import (
    ConversationPage,
    ConversationRecord,
    InvalidCursorError,
    MessageRecord,
)


def _locked(conversation: ConversationRecord, now: datetime) -> bool:
    return conversation.active_run_id is not None and (
        conversation.locked_until is None or conversation.locked_until > now
    )


class InMemoryConversationRepository:
    def __init__(self) -> None:
        self._conversations: dict[str, ConversationRecord] = {}
        self._messages: dict[str, list[MessageRecord]] = {}

    async def create(self, conversation: ConversationRecord) -> None:
        self._conversations[conversation.id] = conversation
        self._messages[conversation.id] = []

    async def get(self, conversation_id: str, subject_id: str) -> ConversationRecord | None:
        found = self._conversations.get(conversation_id)
        return found if found and found.subject_id == subject_id else None

    async def list_for(
        self, subject_id: str, limit: int, cursor: str | None = None
    ) -> ConversationPage:
        mine = sorted(
            (c for c in self._conversations.values() if c.subject_id == subject_id),
            key=lambda c: (c.updated_at, c.id),
            reverse=True,
        )
        ids = [c.id for c in mine]
        if cursor is not None and cursor not in ids:
            raise InvalidCursorError("unknown cursor")
        start = 0 if cursor is None else ids.index(cursor) + 1
        page = tuple(mine[start : start + limit])
        return ConversationPage(page, page[-1].id if start + limit < len(mine) else None)

    async def add_message(self, message: MessageRecord, expires_at: datetime) -> None:
        conversation = self._conversations[message.conversation_id]
        self._messages[conversation.id].append(message)
        self._conversations[conversation.id] = replace(
            conversation, updated_at=message.created_at, expires_at=expires_at
        )

    async def messages(self, conversation_id: str) -> Sequence[MessageRecord]:
        return list(self._messages.get(conversation_id, []))

    async def claim(
        self, conversation_id: str, run_id: str, now: datetime, until: datetime
    ) -> bool:
        conversation = self._conversations.get(conversation_id)
        if conversation is None or _locked(conversation, now):
            return False
        self._conversations[conversation_id] = replace(
            conversation, active_run_id=run_id, locked_until=until
        )
        return True

    async def set_generated_title(self, conversation_id: str, title: str) -> bool:
        conversation = self._conversations.get(conversation_id)
        if conversation is None or conversation.title_locked:
            return False
        self._conversations[conversation_id] = replace(conversation, title=title)
        return True

    async def rename(self, conversation_id: str, subject_id: str, title: str) -> bool:
        conversation = await self.get(conversation_id, subject_id)
        if conversation is None:
            return False
        self._conversations[conversation_id] = replace(conversation, title=title, title_locked=True)
        return True

    async def release(self, conversation_id: str, run_id: str) -> None:
        conversation = self._conversations.get(conversation_id)
        if conversation and conversation.active_run_id == run_id:
            self._conversations[conversation_id] = replace(
                conversation, active_run_id=None, locked_until=None
            )

    async def release_all(self) -> None:
        for key, conversation in self._conversations.items():
            self._conversations[key] = replace(conversation, active_run_id=None, locked_until=None)

    async def delete(self, conversation_id: str, subject_id: str, now: datetime) -> bool:
        found = await self.get(conversation_id, subject_id)
        if found is None or _locked(found, now):
            return False
        self._remove(conversation_id)
        return True

    async def delete_expired(self, now: datetime) -> int:
        expired = [c.id for c in self._conversations.values() if c.expires_at <= now]
        for conversation_id in expired:
            self._remove(conversation_id)
        return len(expired)

    def _remove(self, conversation_id: str) -> None:
        del self._conversations[conversation_id]
        del self._messages[conversation_id]
