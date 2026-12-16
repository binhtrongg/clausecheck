"""Plan once: one planning round for most questions, a second only when a rule asks for it.

The rule is code, not the model's own view of whether it needs more: a question that came with
a file, a first round whose searches found no article, or a first round with several searches.
"""

from dataclasses import dataclass

# Planning rounds allowed when plan_once is on.
PLAN_ONCE_ROUNDS = 2
# A first round this long has already split the question into parts: plan the rest again.
SEARCHES_FOR_SECOND_ROUND = 3

PLAN_ONCE_ADDENDUM = (
    "Trong lượt lập kế hoạch này, hãy gọi ngay đủ mọi truy vấn tìm kiếm và công cụ tính cần để "
    "trả lời, mỗi ý một truy vấn. Có thể không có lượt nào sau lượt này."
)


@dataclass(frozen=True)
class FirstRound:
    """What the first planning round did: searches run, articles they returned, a file given."""

    searches: int
    articles: int
    attachment: bool


def needs_second_round(first: FirstRound) -> bool:
    if first.attachment:
        return True
    if first.searches >= SEARCHES_FOR_SECOND_ROUND:
        return True
    # A failed call returns no article either, so it counts here too.
    return first.searches > 0 and first.articles == 0
