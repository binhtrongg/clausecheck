"""A reopened conversation says which answers were rated, read from the feedback table."""

import dataclasses
from datetime import UTC, datetime

from app.composition import build_container, chat_service, conversation_service
from app.config import Settings
from events.schema import RunStart
from ports.feedback_repository import Feedback
from tests.slice.support import CALLER, ask, build_pipeline, quota_service

NOW = datetime(2026, 12, 9, 8, tzinfo=UTC)


async def test_each_answer_carries_the_rating_its_owner_gave_and_nothing_else() -> None:
    container = dataclasses.replace(
        build_container(Settings()),
        pipeline=await build_pipeline(["Đúng [Điều 2].", "Đúng [Điều 2]."]),
    )
    conversations = conversation_service(container, Settings())
    service = chat_service(container, quota_service(), conversations, 30.0)
    first = await ask(service, "hỏi một")
    start = first[0]
    assert isinstance(start, RunStart) and start.conversation_id is not None
    await ask(service, "hỏi hai", conversation_id=start.conversation_id)

    feedback = container.repositories.feedback
    runs = await conversations.get(CALLER.subject, start.conversation_id)
    first_run, second_run = runs.messages[0].run_id, runs.messages[2].run_id
    await feedback.save(Feedback(first_run, CALLER.subject.id, "down", NOW))
    # A rating filed under another subject is never shown to this caller.
    await feedback.save(Feedback(second_run, "someone-else", "up", NOW))

    reopened = await conversations.get(CALLER.subject, start.conversation_id)
    assert [(m.role, m.feedback) for m in reopened.messages] == [
        ("user", None),
        ("assistant", "down"),
        ("user", None),
        ("assistant", None),
    ]
