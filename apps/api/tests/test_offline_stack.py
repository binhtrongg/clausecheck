"""Without provider keys the app still answers, with a text that says it is a sample."""

import pytest

from app.composition import build_container
from app.config import Profile, Settings
from app.providers import OFFLINE_REPLY
from events.schema import ErrorEvent, TextDelta
from ingestion.index.law_index import index_law
from tests.slice.support import ask, chat_for


@pytest.mark.parametrize("profile", ["default", "shipping", "shipping_v2"])
async def test_a_question_is_answered_offline(profile: Profile) -> None:
    container = build_container(Settings(profile=profile), persist_ledger=False)
    await index_law(
        container.catalog,
        container.embedder,
        container.vector_store,
        collection=container.collection,
        law_id=container.pipeline.retriever.law_id,
    )
    events = await ask(chat_for(container), "thử việc bao lâu?")
    assert not [e for e in events if isinstance(e, ErrorEvent)]
    deltas = (getattr(e, "delta", None) for e in events)
    assert OFFLINE_REPLY in "".join(d.text for d in deltas if isinstance(d, TextDelta))
