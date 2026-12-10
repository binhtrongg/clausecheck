"""The eval measures what the user gets: the streamed text, unless the legacy path is asked."""

import argparse
import dataclasses

import pytest
from eval.runners.dataset import DevQuestion
from eval.runners.delivery import add_delivery_argument, streaming_for
from eval.runners.dev_run import answer_all
from eval.runners.report import QuestionResult

from adapters.fakes.llm import ScriptedLLM
from agent.answer import AnswerPipeline
from agent.draft import UNCITED_FALLBACK, UNCITED_NOTE
from app.composition import Container, build_container
from app.config import Settings
from tests.slice.support import build_pipeline

UNCITED = "Cứ làm thế nào cũng được."
QUESTION = DevQuestion(
    id="q1",
    group="A",
    question="Thử việc bao lâu?",
    has_attachment=False,
    attachments=[],
    expected=[2],
    label_verified=False,
    core=[2],
    roles_reviewed=False,
)


async def container_with(llm: ScriptedLLM, *, stream: bool) -> Container:
    base = await build_pipeline([])
    return dataclasses.replace(
        build_container(Settings(streaming=stream)),
        pipeline=AnswerPipeline(base.retriever, llm, top_k=2, stream=stream),
    )


def result() -> QuestionResult:
    return QuestionResult(
        id="q1", group="A", expected=[2], core=[2], ranked=[2], label_verified=False
    )


def parse(*flags: str) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    add_delivery_argument(parser)
    return parser.parse_args(list(flags))


def test_the_default_is_the_delivery_configuration_and_the_legacy_path_needs_a_flag() -> None:
    assert streaming_for(parse()) is True
    assert streaming_for(parse("--whole-answer")) is False
    assert Settings().streaming is True


async def test_a_streamed_answer_is_recorded_as_the_user_saw_it() -> None:
    container = await container_with(ScriptedLLM([UNCITED, "unused"]), stream=True)
    scored = result()
    assert await answer_all(container, [QUESTION], [scored]) is None
    assert scored.answer is not None
    assert scored.answer.streamed is True
    assert scored.answer.text == UNCITED + UNCITED_NOTE
    assert scored.answer.llm_calls == 1 and scored.answer.rejected_text is None


async def test_the_legacy_path_asks_again_and_records_the_refusal() -> None:
    container = await container_with(ScriptedLLM([UNCITED, UNCITED]), stream=False)
    scored = result()
    await answer_all(container, [QUESTION], [scored])
    assert scored.answer is not None
    assert scored.answer.streamed is False
    assert (scored.answer.text, scored.answer.llm_calls) == (UNCITED_FALLBACK, 2)
    assert scored.answer.rejected_text == UNCITED


@pytest.mark.parametrize("stream", [True, False])
async def test_a_cited_answer_reads_the_same_on_both_paths(stream: bool) -> None:
    text = "Thử việc tối đa 60 ngày [Điều 2]."
    container = await container_with(ScriptedLLM([text]), stream=stream)
    scored = result()
    await answer_all(container, [QUESTION], [scored])
    assert scored.answer is not None and scored.answer.text == text
