"""The article lookup, on over shipping_v2: only what is retrieved for a named article differs.

No profile turns the flag on; these runs set it by hand.
"""

import pytest

from adapters.fakes.event_sink import RecordingEventSink
from ports.llm_client import ChatMessage, ToolCall
from tests.slice.test_xref_agent import container_for, emitter

# Real article numbers of the law; the fake embedder ranks neither of them first by meaning.
NAMING = "Điều 35 quy định gì?"
NOT_NAMING = [
    "Điều 5 của hợp đồng ghi tôi phải đền 3 tháng lương",
    "Điều 5 trong hợp đồng lao động của tôi có hợp lệ không?",
    "Điều 999 quy định gì?",
    "Nghỉ phép năm được bao nhiêu ngày?",
]


async def _turn(question: str, *, lookup: bool) -> list[list[ChatMessage]]:
    """What the model is sent in a turn that searches with the question as asked."""
    container, llm = await container_for("shipping_v2", explicit_article_lookup=lookup)
    search = ToolCall("c1", "search_law", f'{{"query": "{question}"}}')
    llm.queue((search,), "xong", "Theo [Điều 2].")
    await container.pipeline.run(question, emitter(RecordingEventSink()))
    return [list(request) for request in llm.requests]


@pytest.mark.parametrize("question", NOT_NAMING)
async def test_without_a_named_article_of_the_law_nothing_differs(question: str) -> None:
    assert await _turn(question, lookup=True) == await _turn(question, lookup=False)


async def test_a_named_article_is_added_to_the_search_result_and_the_prompt_is_the_same() -> None:
    with_lookup = await _turn(NAMING, lookup=True)
    without = await _turn(NAMING, lookup=False)
    # The first call, before anything is searched, is the same.
    assert with_lookup[0] == without[0]
    assert "Điều 35." not in without[1][-1].content
    assert "Điều 35." in with_lookup[1][-1].content


@pytest.mark.parametrize("question", [NAMING, *NOT_NAMING])
async def test_the_retrieved_list_differs_only_by_the_named_article_in_front(
    question: str,
) -> None:
    on, _ = await container_for("shipping_v2", explicit_article_lookup=True)
    off, _ = await container_for("shipping_v2", explicit_article_lookup=False)
    found = await on.pipeline.retriever.search(question, 5)
    before = await off.pipeline.retriever.search(question, 5)
    if question != NAMING:
        assert found == before
        return
    assert found[0].article_no == 35
    assert found[1:] == [article for article in before if article.article_no != 35]
