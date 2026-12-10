"""Pick the recent turns that go into the next prompt."""

from collections.abc import Sequence
from dataclasses import dataclass

from agent.context import Recall
from agent.no_search import is_pure_courtesy
from app.conversation.policy import HistoryPolicy
from ports.conversation_repository import MessageRecord
from ports.llm_client import ChatMessage


def _tokens(text: str, policy: HistoryPolicy) -> int:
    return max(int(len(text) / policy.chars_per_token), 1)


def _answered_turns(messages: Sequence[MessageRecord]) -> list[tuple[MessageRecord, MessageRecord]]:
    """Question and complete answer of the same run. A run that failed leaves no turn."""
    answers = {m.run_id: m for m in messages if m.role == "assistant" and m.status == "complete"}
    return [(m, answers[m.run_id]) for m in messages if m.role == "user" and m.run_id in answers]


# How many of the user's latest messages are remembered for the planner.
RECALLED_QUESTIONS = 4


@dataclass(frozen=True)
class History:
    # The newest turns, for the answer.
    messages: tuple[ChatMessage, ...] = ()
    recall: Recall = Recall()


def select_history(
    messages: Sequence[MessageRecord], policy: HistoryPolicy
) -> tuple[ChatMessage, ...]:
    """The newest answered turns that fit both the message count and the token budget.

    Turns are kept whole, so the prompt never starts with an answer to a missing question.
    """
    chosen: list[tuple[MessageRecord, MessageRecord]] = []
    used = 0
    for turn in reversed(_answered_turns(messages)):
        cost = sum(_tokens(m.content, policy) for m in turn)
        if used + cost > policy.token_budget or (len(chosen) + 1) * 2 > policy.max_messages:
            break
        chosen.append(turn)
        used += cost
    return tuple(
        ChatMessage(role=m.role, content=m.content)
        for question, answer in reversed(chosen)
        for m in (question, answer)
    )


def build_recall(messages: Sequence[MessageRecord]) -> Recall:
    """Taken from every stored message, not from the window: facts given early still count."""
    asked = [m.content for m in messages if m.role == "user" and not is_pure_courtesy(m.content)]
    answers = [
        answer.content
        for question, answer in _answered_turns(messages)
        if not is_pure_courtesy(question.content)
    ]
    used = dict.fromkeys(
        number
        for m in messages
        for number in (*m.article_ids, *(ref.article_no for ref in m.citations))
    )
    return Recall(tuple(asked[-RECALLED_QUESTIONS:]), tuple(used), answers[-1] if answers else "")
