"""What a user's message says it was sent with: names, kinds, sizes and expiry, owner only."""

import dataclasses
from datetime import timedelta

import pytest

from adapters.fakes.clock import FixedClock
from adapters.fakes.llm import ScriptedLLM
from agent.answer import AnswerPipeline
from app.auth.subject import Subject
from app.chat.service import ChatService
from app.chat.state import Caller
from app.composition import Container, chat_service
from app.conversation.errors import ConversationNotFoundError
from app.conversation.service import ConversationService
from app.upload.service import UploadService
from contract.models import Conversation, MessageAttachment
from events.schema import RunStart
from ingestion.attachments.names import FILENAME_MAX_CHARS, clean_filename
from ports.conversation_repository import AttachmentRef, ConversationRecord, MessageRecord
from tests.slice.support import build_pipeline, conversations_for, quota_service
from tests.upload_support import (
    ADDRESS,
    ALICE,
    BOB,
    LONG_TEXT,
    container_with,
    png,
    service_for,
    text_pdf,
)

REPLIES = ["Trả lời [Điều 2]."] * 6


async def _setup() -> tuple[ChatService, UploadService, ConversationService, Container, FixedClock]:
    container, clock = container_with()
    base = await build_pipeline([])
    pipeline = AnswerPipeline(base.retriever, ScriptedLLM(REPLIES), top_k=2)
    container = dataclasses.replace(container, pipeline=pipeline)
    uploads = service_for(container)
    conversations = conversations_for(container)
    chat = chat_service(container, quota_service(), conversations, 30.0, uploads)
    return chat, uploads, conversations, container, clock


async def _upload(uploads: UploadService, name: str, data: bytes) -> str:
    started = await uploads.accept(ALICE, ADDRESS, name, data)
    await uploads.wait_idle()
    return started.doc_id


async def _ask(chat: ChatService, who: Subject, doc_ids: list[str]) -> str:
    opened = await chat.open("hỏi", Caller(who, ADDRESS), None, doc_ids)
    events = [event async for event in chat.stream(opened)]
    started = next(e for e in events if isinstance(e, RunStart))
    assert started.conversation_id is not None
    return started.conversation_id


def _user_message_attachments(conversation: Conversation) -> list[MessageAttachment]:
    return next(m for m in conversation.messages if m.role == "user").attachments


async def test_a_message_without_files_has_an_empty_list() -> None:
    chat, _, conversations, _, _ = await _setup()
    conversation_id = await _ask(chat, ALICE, [])
    conversation = await conversations.get(ALICE, conversation_id)
    assert all(m.attachments == [] for m in conversation.messages)


async def test_a_message_lists_its_files_with_name_kind_and_size() -> None:
    chat, uploads, conversations, _, _ = await _setup()
    pdf = text_pdf(LONG_TEXT)
    image = png()
    ids = [await _upload(uploads, "Hợp đồng ký.pdf", pdf), await _upload(uploads, "ảnh.png", image)]
    conversation = await conversations.get(ALICE, await _ask(chat, ALICE, ids))
    assert _user_message_attachments(conversation) == [
        MessageAttachment(
            id=ids[0], name="Hợp đồng ký.pdf", kind="pdf", size_bytes=len(pdf), status="available"
        ),
        MessageAttachment(
            id=ids[1], name="ảnh.png", kind="image", size_bytes=len(image), status="available"
        ),
    ]
    assistant = next(m for m in conversation.messages if m.role == "assistant")
    assert assistant.attachments == []


async def test_files_past_their_time_are_expired_but_keep_their_facts() -> None:
    chat, uploads, conversations, _, clock = await _setup()
    doc_id = await _upload(uploads, "hd.pdf", text_pdf(LONG_TEXT))
    conversation_id = await _ask(chat, ALICE, [doc_id])
    clock.advance(timedelta(hours=25))
    # The cleanup job removes the document row and its files; the message still has its facts.
    assert await uploads.delete_expired() == 1
    conversation = await conversations.get(ALICE, conversation_id)
    (attachment,) = _user_message_attachments(conversation)
    assert (attachment.name, attachment.kind, attachment.status) == ("hd.pdf", "pdf", "expired")


async def test_a_file_is_expired_by_its_time_even_before_the_job_has_run() -> None:
    chat, uploads, conversations, _, clock = await _setup()
    doc_id = await _upload(uploads, "hd.pdf", text_pdf(LONG_TEXT))
    conversation_id = await _ask(chat, ALICE, [doc_id])
    clock.advance(timedelta(hours=25))
    conversation = await conversations.get(ALICE, conversation_id)
    assert _user_message_attachments(conversation)[0].status == "expired"


async def test_a_record_without_a_name_or_size_is_shown_as_unknown_not_guessed() -> None:
    container, clock = container_with()
    conversations = conversations_for(container)
    repository = container.repositories.conversations
    now = clock.now()
    week = now + timedelta(days=7)
    await repository.create(ConversationRecord("c_old", ALICE.id, now, now, week))
    old = AttachmentRef("d_old", None, None, None, now + timedelta(hours=1))
    await repository.add_message(
        MessageRecord("m1", "c_old", "r1", "user", "hỏi", "complete", now, attachments=(old,)),
        week,
    )
    conversation = await conversations.get(ALICE, "c_old")
    assert _user_message_attachments(conversation) == [
        MessageAttachment(id="d_old", name=None, kind=None, size_bytes=None, status="available")
    ]


async def test_only_the_owner_sees_the_attachments_of_a_conversation() -> None:
    chat, uploads, conversations, _, _ = await _setup()
    doc_id = await _upload(uploads, "hd.pdf", text_pdf(LONG_TEXT))
    conversation_id = await _ask(chat, ALICE, [doc_id])
    with pytest.raises(ConversationNotFoundError):
        await conversations.get(BOB, conversation_id)


async def test_the_response_has_no_content_key_text_or_url() -> None:
    chat, uploads, conversations, _, _ = await _setup()
    doc_id = await _upload(uploads, "hd.pdf", text_pdf(LONG_TEXT))
    conversation = await conversations.get(ALICE, await _ask(chat, ALICE, [doc_id]))
    (attachment,) = _user_message_attachments(conversation)
    assert set(attachment.model_dump()) == {"id", "name", "kind", "size_bytes", "status"}
    assert LONG_TEXT not in conversation.model_dump_json()
    assert "users/" not in conversation.model_dump_json()


async def test_a_file_name_is_cleaned_when_it_is_stored() -> None:
    chat, uploads, conversations, _, _ = await _setup()
    long_name = "a" * 200 + ".pdf"
    ids = [
        await _upload(uploads, "hd\n\x00‮.pdf", text_pdf(LONG_TEXT)),
        await _upload(uploads, long_name, text_pdf(LONG_TEXT)),
    ]
    conversation = await conversations.get(ALICE, await _ask(chat, ALICE, ids))
    names = [a.name for a in _user_message_attachments(conversation)]
    assert names[0] == "hd.pdf"
    assert names[1] is not None and len(names[1]) == FILENAME_MAX_CHARS


def test_clean_filename_keeps_vietnamese_and_falls_back_for_nothing_left() -> None:
    assert clean_filename("  Hợp đồng lao động.pdf ") == "Hợp đồng lao động.pdf"
    assert clean_filename("\n\t\x00") == "file"
    assert clean_filename("") == "file"
