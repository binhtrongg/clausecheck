"""Four questions with `user_article_hint` off and on: which tools does the planner call?

Real calls (the planner and the embeddings), no answer is written, one ledger capped at
0.03 USD that holds across reruns. In apps/api:

    PYTHONPATH=.:../.. uv run python -m eval.runners.article_hint_trial
"""

import asyncio
from pathlib import Path

from adapters.fakes.event_sink import RecordingEventSink
from adapters.system_clock import SystemClock
from agent.agentic import AgenticSearch
from app.composition import Container, build_container
from app.composition.ai import build_agent
from app.config import Settings
from events.emitter import RunEmitter
from ingestion.index.law_index import index_law

BUDGET_USD = 0.03
LEDGER = Path("../../data/cache/usage-article-hint.json")
QUESTIONS = (
    "Điều 46 quy định gì?",
    "Điều 35 khoản 1 nói gì về báo trước?",
    "Hợp đồng của em ghi điều 5 là phải nghỉ không lương, vậy có đúng luật không?",
    "Em làm đủ 12 tháng thì được nghỉ phép năm bao nhiêu ngày?",
)


def trial_settings(*, hint: bool) -> Settings:
    return Settings(
        profile="shipping_v2",
        user_article_hint=hint,
        vector_store="memory",
        storage="memory",
        max_run_usd=BUDGET_USD,
        max_session_usd=BUDGET_USD,
        usage_ledger_file=LEDGER,
    )


async def trial(container: Container, settings: Settings) -> list[str]:
    """One line per question: the planner's tool calls, with the flag as `settings` has it."""
    agent = build_agent(settings, container.llm, container.pipeline.retriever, container.catalog)
    if not isinstance(agent, AgenticSearch):
        raise TypeError("the trial needs the tool loop")
    lines = []
    for question in QUESTIONS:
        emitter = RunEmitter(RecordingEventSink(), SystemClock(), "article-hint-trial")
        outcome = await agent.search(question, emitter)
        calls = ", ".join(f"{call.name}({call.argument})" for call in outcome.tool_calls)
        lines.append(f"hint={settings.user_article_hint} | {question} | {calls or 'no tool call'}")
    return lines


async def main() -> None:
    hinted = trial_settings(hint=True)
    if "fake" in (hinted.generator_provider, hinted.embedder_provider):
        raise SystemExit("set the real generator and embedder providers for this trial")
    # One container: two usage meters would overwrite each other's ledger.
    container = build_container(hinted, persist_ledger=True)
    await index_law(
        container.catalog,
        container.embedder,
        container.vector_store,
        collection=container.collection,
        law_id=hinted.law_id,
    )
    # With the flag first: it is what has to be seen if the cap stops the run.
    for settings in (hinted, trial_settings(hint=False)):
        print("\n".join(await trial(container, settings)))
    print(f"spent in this ledger: {container.meter.session_usd:.4f} USD of {BUDGET_USD}")


if __name__ == "__main__":
    asyncio.run(main())
