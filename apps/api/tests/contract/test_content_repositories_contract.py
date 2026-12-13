"""DocumentRepository and ConversationRepository: ownership, locks, paging and expiry."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from app.composition.storage import Repositories
from ports.conversation_repository import (
    AttachmentRef,
    CitationRef,
    ConversationRecord,
    InvalidCursorError,
    MessageRecord,
)
from ports.document_repository import DocumentRecord
from tests.contract.repositories import repositories

__all__ = ["repositories"]  # the shared fixture

NOW = datetime(2026, 12, 9, 8, tzinfo=UTC)
LATER = NOW + timedelta(days=1)
UNTIL = NOW + timedelta(minutes=5)


def _document(doc_id: str, user_id: str = "u1") -> DocumentRecord:
    return DocumentRecord(doc_id, user_id, "pending", "hash", NOW, LATER, filename="hợp đồng.pdf")


def _conversation(key: str, subject_id: str = "u1", minutes: int = 0) -> ConversationRecord:
    at = NOW + timedelta(minutes=minutes)
    return ConversationRecord(key, subject_id, at, at, LATER, preview=f"hỏi {key}")


def _message(key: str, conversation_id: str) -> MessageRecord:
    return MessageRecord(
        key,
        conversation_id,
        "r1",
        "assistant",
        "nội dung",
        "complete",
        NOW,
        (CitationRef("lao-dong-2019", 25), CitationRef("lao-dong-2019", 26, "1")),
        (25, 26, 41),
    )


async def test_a_document_is_visible_to_its_owner_only(repositories: Repositories) -> None:
    documents = repositories.documents
    await documents.add(_document("d1"))
    assert await documents.get("d1", "u1") == _document("d1")
    assert await documents.get("d1", "u2") is None


async def test_documents_update_fail_and_expire(repositories: Repositories) -> None:
    documents = repositories.documents
    await documents.add(_document("d1"))
    await documents.add(_document("d2"))
    ready = replace(_document("d1"), status="ready", pages=2, pages_done=2, tokens=50)
    await documents.update(ready)
    assert await documents.fail_pending("internal_error") == 1
    assert await documents.get("d1", "u1") == ready
    assert sorted(d.doc_id for d in await documents.delete_expired(LATER)) == ["d1", "d2"]


async def test_someone_elses_conversation_looks_missing(repositories: Repositories) -> None:
    conversations = repositories.conversations
    await conversations.create(_conversation("c1"))
    assert await conversations.get("c1", "u2") is None
    assert await conversations.delete("c1", "u2", NOW) is False
    assert await conversations.delete("c1", "u1", NOW) is True
    assert await conversations.get("c1", "u1") is None


async def test_messages_keep_order_and_citation_references(repositories: Repositories) -> None:
    conversations = repositories.conversations
    await conversations.create(_conversation("c1"))
    for key in ("m2", "m1"):
        await conversations.add_message(_message(key, "c1"), LATER + timedelta(days=1))
    assert list(await conversations.messages("c1")) == [_message("m2", "c1"), _message("m1", "c1")]
    touched = await conversations.get("c1", "u1")
    assert touched is not None
    assert touched.expires_at == LATER + timedelta(days=1)


async def test_only_one_run_can_hold_a_conversation(repositories: Repositories) -> None:
    conversations = repositories.conversations
    await conversations.create(_conversation("c1"))
    claims = await asyncio.gather(
        *(conversations.claim("c1", f"r{n}", NOW, UNTIL) for n in range(5))
    )
    assert sum(claims) == 1
    await conversations.release("c1", "someone-else")
    assert await conversations.claim("c1", "r9", NOW, UNTIL) is False
    await conversations.release_all()
    assert await conversations.claim("c1", "r9", NOW, UNTIL) is True


async def test_conversations_are_paged_newest_first(repositories: Repositories) -> None:
    conversations = repositories.conversations
    for number in range(3):
        await conversations.create(_conversation(f"c{number}", minutes=number))
    await conversations.create(_conversation("other", "u2"))
    first = await conversations.list_for("u1", 2)
    rest = await conversations.list_for("u1", 2, first.next_cursor)
    assert [c.id for c in (*first.items, *rest.items)] == ["c2", "c1", "c0"]
    assert rest.next_cursor is None
    with pytest.raises(InvalidCursorError):
        await conversations.list_for("u1", 2, "other")


async def test_expired_conversations_take_their_messages(repositories: Repositories) -> None:
    conversations = repositories.conversations
    await conversations.create(_conversation("c1"))
    await conversations.add_message(_message("m1", "c1"), LATER)
    assert await conversations.delete_expired(NOW) == 0
    assert await conversations.delete_expired(LATER) == 1
    assert list(await conversations.messages("c1")) == []


async def test_a_conversation_with_a_run_in_progress_cannot_be_deleted(
    repositories: Repositories,
) -> None:
    conversations = repositories.conversations
    await conversations.create(_conversation("c1"))
    assert await conversations.claim("c1", "r1", NOW, UNTIL)
    assert await conversations.delete("c1", "u1", NOW) is False
    await conversations.release("c1", "r1")
    assert await conversations.delete("c1", "u1", NOW) is True


async def test_a_lock_that_lapsed_can_be_taken_over_and_stops_blocking_delete(
    repositories: Repositories,
) -> None:
    conversations = repositories.conversations
    await conversations.create(_conversation("c1"))
    assert await conversations.claim("c1", "r1", NOW, UNTIL)
    assert await conversations.claim("c1", "r2", UNTIL - timedelta(seconds=1), UNTIL) is False
    after = UNTIL + timedelta(seconds=1)
    assert await conversations.claim("c1", "r2", after, after + timedelta(minutes=5)) is True
    held = await conversations.get("c1", "u1")
    assert held is not None and held.active_run_id == "r2"
    # r1 is gone: it must not release the lock that r2 now holds.
    await conversations.release("c1", "r1")
    later = after + timedelta(minutes=6)
    assert await conversations.delete("c1", "u1", later) is True


async def test_a_generated_title_is_stored_until_the_owner_renames(
    repositories: Repositories,
) -> None:
    conversations = repositories.conversations
    await conversations.create(_conversation("c1"))
    assert await conversations.set_generated_title("c1", "Tên máy đặt") is True
    stored = await conversations.get("c1", "u1")
    assert stored is not None and (stored.title, stored.title_locked) == ("Tên máy đặt", False)

    assert await conversations.rename("c1", "u1", "Tên của chủ") is True
    # Once renamed by hand, a generated title is refused and nothing changes.
    assert await conversations.set_generated_title("c1", "Tên máy khác") is False
    renamed = await conversations.get("c1", "u1")
    assert renamed is not None and (renamed.title, renamed.title_locked) == ("Tên của chủ", True)


async def test_only_the_owner_can_rename_and_a_missing_conversation_is_refused(
    repositories: Repositories,
) -> None:
    conversations = repositories.conversations
    await conversations.create(_conversation("c1"))
    assert await conversations.rename("c1", "u2", "Của người khác") is False
    assert await conversations.rename("missing", "u1", "x") is False
    assert await conversations.set_generated_title("missing", "x") is False
    untouched = await conversations.get("c1", "u1")
    assert untouched is not None and untouched.title == "" and not untouched.title_locked


async def test_renaming_does_not_move_the_conversation_in_the_list(
    repositories: Repositories,
) -> None:
    conversations = repositories.conversations
    await conversations.create(_conversation("old", minutes=0))
    await conversations.create(_conversation("new", minutes=10))
    await conversations.rename("old", "u1", "Đổi tên")
    page = await conversations.list_for("u1", 10)
    assert [c.id for c in page.items] == ["new", "old"]


async def test_a_message_keeps_its_attachment_facts_after_the_document_is_deleted(
    repositories: Repositories,
) -> None:
    documents, conversations = repositories.documents, repositories.conversations
    await documents.add(
        replace(_document("d1"), kind="pdf", size_bytes=1536, expires_at=NOW + timedelta(hours=1))
    )
    await conversations.create(_conversation("c1"))
    refs = (
        AttachmentRef("d1", "hợp đồng.pdf", "pdf", 1536, NOW + timedelta(hours=1)),
        AttachmentRef("d_old", None, None, None, NOW + timedelta(hours=1)),
    )
    question = MessageRecord("m1", "c1", "r1", "user", "hỏi", "complete", NOW, attachments=refs)
    await conversations.add_message(question, LATER)
    (expired,) = await documents.delete_expired(NOW + timedelta(hours=2))
    assert (expired.kind, expired.size_bytes) == ("pdf", 1536)
    assert await documents.get("d1", "u1") is None
    (stored,) = await conversations.messages("c1")
    assert stored.attachments == refs


async def test_an_older_document_has_no_kind_or_size(repositories: Repositories) -> None:
    await repositories.documents.add(_document("d1"))
    found = await repositories.documents.get("d1", "u1")
    assert found is not None and (found.kind, found.size_bytes) == (None, None)
