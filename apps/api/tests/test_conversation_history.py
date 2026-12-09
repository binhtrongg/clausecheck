"""Which earlier turns go into the next prompt: newest first, whole turns, within both limits."""

from datetime import UTC, datetime

from app.conversation.history import select_history
from app.conversation.policy import HistoryPolicy
from ports.conversation_repository import MessageRecord, MessageRole, MessageStatus

NOW = datetime(2026, 12, 9, 8, tzinfo=UTC)


def _policy(max_messages: int = 10, budget: int = 1000) -> HistoryPolicy:
    # One character is one token, to keep the numbers readable.
    return HistoryPolicy(max_messages, budget, chars_per_token=1.0, preview_chars=80)


def _message(
    key: str, run: str, role: MessageRole, text: str, status: MessageStatus = "complete"
) -> MessageRecord:
    return MessageRecord(key, "c1", run, role, text, status, NOW)


def _turn(
    run: str, question: str, answer: str, status: MessageStatus = "complete"
) -> list[MessageRecord]:
    return [
        _message(f"q{run}", run, "user", question),
        _message(f"a{run}", run, "assistant", answer, status),
    ]


def _texts(messages: list[MessageRecord], policy: HistoryPolicy) -> list[str]:
    return [m.content for m in select_history(messages, policy)]


def test_turns_keep_their_order() -> None:
    messages = _turn("1", "hỏi 1", "đáp 1") + _turn("2", "hỏi 2", "đáp 2")
    assert _texts(messages, _policy()) == ["hỏi 1", "đáp 1", "hỏi 2", "đáp 2"]


def test_the_oldest_turns_are_dropped_first_when_the_budget_is_small() -> None:
    messages = _turn("1", "aaaa", "bbbb") + _turn("2", "cc", "dd")
    assert _texts(messages, _policy(budget=4)) == ["cc", "dd"]


def test_a_turn_is_never_cut_in_half() -> None:
    messages = _turn("1", "aaaa", "bbbb")
    assert _texts(messages, _policy(budget=5)) == []


def test_the_message_count_limit_counts_both_sides_of_a_turn() -> None:
    messages = _turn("1", "a", "a") + _turn("2", "b", "b") + _turn("3", "c", "c")
    assert _texts(messages, _policy(max_messages=4)) == ["b", "b", "c", "c"]


def test_a_failed_or_cancelled_answer_leaves_no_turn() -> None:
    messages = (
        _turn("1", "hỏi 1", "đáp 1")
        + _turn("2", "hỏi 2", "", "error")
        + _turn("3", "hỏi 3", "một nửa", "partial")
        + _turn("4", "hỏi 4", "dừng", "cancelled")
        + _turn("5", "hỏi 5", "đáp 5")
    )
    assert _texts(messages, _policy()) == ["hỏi 1", "đáp 1", "hỏi 5", "đáp 5"]


def test_no_history_is_an_empty_prompt_addition() -> None:
    assert select_history([], _policy()) == ()
    assert select_history(_turn("1", "a", "b"), _policy(max_messages=0)) == ()
