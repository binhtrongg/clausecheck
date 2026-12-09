"""Naming a new conversation: the temporary title, the background call and what it may touch."""

import asyncio
import dataclasses
from collections.abc import Sequence
from datetime import UTC, datetime

import pytest

from adapters.fakes.activity import InMemoryRunLog
from adapters.fakes.llm import ScriptedLLM
from agent.answer import Answer
from agent.context import RunContext
from app.chat.service import ChatService
from app.composition import (
    Container,
    build_container,
    chat_service,
    conversation_service,
    title_service,
)
from app.config import Settings
from app.conversation.service import ConversationService
from events.emitter import RunEmitter
from events.schema import QuotaUpdate, RunStart, RunStop, TitleEvent
from ports.errors import PortError
from ports.llm_client import ChatMessage, CompletionLimits, LLMResponse
from ports.run_log import RunRecord
from tests.slice.support import CALLER, RUN_MAX_SECONDS, ask, build_pipeline, quota_service

LONG_QUESTION = "Tôi làm việc được ba năm và công ty cho tôi nghỉ việc không báo trước thì sao?"
TEMPORARY = "Tôi làm việc được ba năm và công ty cho…"
GENERATED = "Trợ cấp mất việc làm"
DAILY_LIMIT = 5


class TitleLLM(ScriptedLLM):
    """Answers the naming call the way a test says, and counts what it was asked."""

    def __init__(self, container: Container) -> None:
        super().__init__([])
        self._container = container
        self.reply = GENERATED
        self.failure: PortError | None = None
        self.delay_s = 0.0
        self.calls = 0

    async def complete_limited(
        self, messages: Sequence[ChatMessage], limits: CompletionLimits
    ) -> LLMResponse:
        self.calls += 1
        self.limits.append(limits)
        self.requests.append(list(messages))
        await asyncio.sleep(self.delay_s)
        if self.failure is not None:
            raise self.failure
        # What a real adapter does after a call: it tells the meter.
        self._container.meter.record(input_tokens=50, output_tokens=8, cost_usd=0.0001)
        return LLMResponse(self.reply, input_tokens=50, output_tokens=8, cost_usd=0.0001)


class Rig:
    """A chat service over fake adapters, with a title model the test controls."""

    def __init__(
        self,
        settings: Settings,
        container: Container,
        llm: TitleLLM,
        run_log: InMemoryRunLog,
    ) -> None:
        self.settings = settings
        self.container = container
        self.llm = llm
        self.run_log = run_log
        self.conversations: ConversationService = conversation_service(container, settings)
        self.titler = title_service(container, self.conversations, settings)
        self.service: ChatService = chat_service(
            container,
            quota_service(DAILY_LIMIT),
            self.conversations,
            RUN_MAX_SECONDS,
            titler=self.titler,
            title_temp_chars=settings.title_temp_chars,
        )

    async def ask(self, question: str = LONG_QUESTION, conversation_id: str | None = None) -> str:
        events = await ask(self.service, question, conversation_id=conversation_id)
        start = events[0]
        assert isinstance(start, RunStart) and start.conversation_id is not None
        await self.service.wait_idle()
        return start.conversation_id

    async def title_of(self, conversation_id: str) -> str:
        return (await self.conversations.get(CALLER.subject, conversation_id)).title

    def runs(self, label: str) -> list[RunRecord]:
        return [run for run in self.run_log.runs.values() if run.label == label]


async def rig(*, auto_title: bool = True, **settings: object) -> Rig:
    config = Settings.model_validate({"auto_title": auto_title} | settings)
    built = build_container(config)
    llm = TitleLLM(built)
    assert isinstance(built.repositories.run_log, InMemoryRunLog)
    container = dataclasses.replace(
        built, llm=llm, pipeline=await build_pipeline(["Đúng [Điều 2]."] * 3)
    )
    return Rig(config, container, llm, built.repositories.run_log)


async def test_the_conversation_starts_with_the_start_of_the_question_as_its_title() -> None:
    chat = await rig(auto_title=False)
    assert await chat.title_of(await chat.ask()) == TEMPORARY


async def test_the_title_is_made_from_the_masked_question() -> None:
    chat = await rig(auto_title=False)
    conversation_id = await chat.ask("a.nguyen@example.com hỏi thử việc")
    assert "example.com" not in await chat.title_of(conversation_id)


async def test_the_model_sees_only_the_masked_question_and_a_prompt_that_forbids_advice() -> None:
    chat = await rig()
    await chat.ask("Liên hệ a.nguyen@example.com về thử việc")
    (request,) = chat.llm.requests
    assert [m.role for m in request] == ["system", "user"]
    assert "example.com" not in request[1].content and "thử việc" in request[1].content
    assert "tối đa 6 từ" in request[0].content and "Không tư vấn" in request[0].content


async def test_the_generated_title_replaces_the_temporary_one() -> None:
    chat = await rig()
    chat.llm.reply = '"Trợ cấp mất việc làm."\n'
    assert await chat.title_of(await chat.ask()) == GENERATED


async def test_the_call_is_small_and_without_reasoning() -> None:
    chat = await rig(title_max_output_tokens=24)
    await chat.ask()
    assert chat.llm.limits == [CompletionLimits(24, reasoning_effort="none")]


@pytest.mark.parametrize("reply", ["", '""', "\n"])
async def test_an_empty_reply_keeps_the_temporary_title(reply: str) -> None:
    chat = await rig()
    chat.llm.reply = reply
    assert await chat.title_of(await chat.ask()) == TEMPORARY


async def test_a_failing_call_keeps_the_temporary_title_and_the_answer_is_stored() -> None:
    chat = await rig()
    chat.llm.failure = PortError("provider down: " + LONG_QUESTION)
    conversation_id = await chat.ask()
    detail = await chat.conversations.get(CALLER.subject, conversation_id)
    assert detail.title == TEMPORARY
    assert [(m.role, m.status) for m in detail.messages] == [
        ("user", "complete"),
        ("assistant", "complete"),
    ]
    assert detail.running is False


async def test_a_call_over_the_timeout_keeps_the_temporary_title() -> None:
    chat = await rig(title_timeout_s=0.05)
    chat.llm.delay_s = 1.0
    assert await chat.title_of(await chat.ask()) == TEMPORARY


async def test_a_title_the_owner_typed_is_never_overwritten() -> None:
    chat = await rig()
    chat.llm.delay_s = 0.1
    events = await ask(chat.service, LONG_QUESTION)
    start = events[0]
    assert isinstance(start, RunStart) and start.conversation_id is not None
    # The owner renames while the background call is still running.
    await chat.conversations.rename(CALLER.subject, start.conversation_id, "Tên của tôi")
    await chat.service.wait_idle()
    assert await chat.title_of(start.conversation_id) == "Tên của tôi"


async def test_only_the_first_message_is_named() -> None:
    chat = await rig()
    conversation_id = await chat.ask()
    await chat.ask("câu thứ hai", conversation_id)
    assert chat.llm.calls == 1


async def test_with_auto_title_off_the_model_is_never_called() -> None:
    chat = await rig(auto_title=False)
    await chat.ask()
    assert chat.llm.calls == 0
    assert chat.titler is None


async def test_the_call_is_booked_under_its_own_label_and_costs_no_question() -> None:
    chat = await rig()
    events = await ask(chat.service, LONG_QUESTION)
    await chat.service.wait_idle()
    (title,) = chat.runs("title")
    (answer,) = chat.runs("chat")
    assert (title.status, title.tokens_in, title.tokens_out) == ("completed", 50, 8)
    # The title's tokens are not the answer's, and its cost is in the day's total.
    assert answer.tokens_in != 50
    today = datetime.now(UTC).date()
    spent = await chat.container.repositories.daily_cost.get(today)
    assert spent.usd == pytest.approx(0.0001)
    # One question was used, not two.
    assert [e.remaining for e in events if isinstance(e, QuotaUpdate)] == [DAILY_LIMIT - 1]


async def test_a_failed_call_is_booked_as_a_failure() -> None:
    chat = await rig()
    chat.llm.failure = PortError("boom")
    await chat.ask()
    (title,) = chat.runs("title")
    assert title.status == "upstream_error"


async def test_a_title_that_comes_in_time_is_sent_before_the_end_of_the_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chat = await rig()
    gate = asyncio.Event()
    answer = chat.container.pipeline.run

    async def held(
        question: str,
        emitter: RunEmitter,
        history: Sequence[ChatMessage] = (),
        context: RunContext | None = None,
    ) -> Answer:
        await gate.wait()
        return await answer(question, emitter, history, context)

    monkeypatch.setattr(chat.container.pipeline, "run", held)
    stored = asyncio.Event()
    store = chat.conversations.set_generated_title

    async def store_then_signal(conversation_id: str, title: str) -> bool:
        done = await store(conversation_id, title)
        stored.set()
        return done

    monkeypatch.setattr(chat.conversations, "set_generated_title", store_then_signal)
    reader = asyncio.create_task(ask(chat.service, LONG_QUESTION))
    # The answer is held back until the title is stored, so the title is early by construction.
    async with asyncio.timeout(5):
        await stored.wait()
    gate.set()
    events = await reader
    start = events[0]
    assert isinstance(start, RunStart)
    sent = [e for e in events if isinstance(e, TitleEvent)]
    assert [(e.conversation_id, e.title) for e in sent] == [(start.conversation_id, GENERATED)]
    assert isinstance(events[-1], RunStop)
    assert [e.seq for e in events] == list(range(1, len(events) + 1))


async def test_a_title_that_comes_after_the_run_is_stored_but_not_sent() -> None:
    chat = await rig()
    chat.llm.delay_s = 0.2
    events = await ask(chat.service, LONG_QUESTION)
    start = events[0]
    assert isinstance(start, RunStart) and start.conversation_id is not None
    assert not any(isinstance(e, TitleEvent) for e in events)
    assert await chat.title_of(start.conversation_id) == TEMPORARY
    await chat.service.wait_idle()
    assert await chat.title_of(start.conversation_id) == GENERATED
