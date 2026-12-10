"""Every Vietnamese label of a step in the event stream, and the helpers that fill them in.

Steps with several wordings keep them as (running, done) pairs: the pair is chosen once per
step, so a step never starts as "Đang đọc" and ends as "Đã xem". Wording is the only thing that
varies: the query, the article numbers and the counts always come from the data.
Errors, refusals and warnings have one fixed sentence each, so they are never ambiguous.
"""

import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from events.schema import StepKind

StepName = Literal[
    "guard",
    "plan",
    "search",
    "evaluate",
    "calc",
    "rewrite",
    "article",
    "search_direct",
    "xref",
    "read",
]

QUERY_LABEL_CHARS = 70
ELLIPSIS = "…"
# Shown beside a number of articles; the first ones are named, the rest are counted.
NAMED_ARTICLES = 2


@dataclass(frozen=True)
class Variant:
    """One wording of a step. `{subject}` and `{count}` are filled in from the data."""

    running: str
    done: str


VARIANTS: Mapping[StepName, tuple[Variant, ...]] = {
    "guard": (
        Variant("Đang xem qua câu hỏi", "Đã xem qua câu hỏi"),
        Variant("Đang đọc câu hỏi của bạn", "Đã đọc câu hỏi"),
        Variant("Đang kiểm tra câu hỏi", "Câu hỏi đã được kiểm tra"),
        Variant("Đang rà lại câu hỏi", "Rà xong câu hỏi"),
        Variant("Đang xem câu hỏi có gì cần lưu ý không", "Câu hỏi đã qua bước kiểm tra"),
    ),
    "plan": (
        Variant("Đang nghĩ xem nên tra điều nào", "Đã biết cần tra gì"),
        Variant("Đang xác định cần tra cứu gì", "Đã xác định xong"),
        Variant("Đang vạch hướng tra cứu", "Đã có hướng tra"),
        Variant("Đang phân tích câu hỏi", "Phân tích xong"),
        Variant("Đang chuẩn bị tra cứu", "Sẵn sàng tra cứu"),
    ),
    "search": (
        Variant("Đang tìm: {subject}", "Tìm được {count}"),
        Variant("Đang tra: {subject}", "Gom được {count} liên quan"),
        Variant("Đang lục lại luật: {subject}", "Thấy {count} đáng xem"),
        Variant("Đang dò trong luật: {subject}", "Có {count} khớp"),
        Variant("Đang lật tìm: {subject}", "Lật ra {count}"),
    ),
    "evaluate": (
        Variant("Đang đọc các điều vừa tìm", "Đã đọc xong"),
        Variant("Đang xem các điều này nói gì", "Đã xem xong"),
        Variant("Đang đối chiếu với câu hỏi", "Đã đối chiếu xong"),
        Variant("Đang cân nhắc xem đã đủ căn cứ chưa", "Đã cân nhắc xong"),
        Variant("Đang đọc kỹ các điều vừa tìm", "Đã đọc kỹ xong"),
    ),
    "calc": (
        Variant("Đang tính: {subject}", "Đã tính: {subject}"),
        Variant("Đang tính toán: {subject}", "Đã tính xong: {subject}"),
        Variant("Đang bấm máy: {subject}", "Đã bấm máy: {subject}"),
    ),
    # Steps with one wording: nothing was asked to vary them.
    "rewrite": (Variant("Đang diễn đạt lại câu hỏi", "Đã diễn đạt lại câu hỏi"),),
    "article": (Variant("Đang đọc {subject}", "Đã đọc {subject}"),),
    "read": (Variant("Đang đọc toàn văn {subject}", "Đã đọc toàn văn {subject}"),),
    "search_direct": (Variant("Đang tìm điều luật liên quan", "Đã tìm điều luật liên quan"),),
    "xref": (
        Variant("Đang lấy thêm {subject} (được dẫn tới)", "Lấy thêm {subject} (được dẫn tới)"),
    ),
}

# The event kind each step is reported under.
STEP_KINDS: Mapping[StepName, StepKind] = {
    "guard": "guard",
    "plan": "plan",
    "search": "search_law",
    "evaluate": "evaluate",
    "calc": "calc",
    "rewrite": "rewrite_query",
    "article": "get_article",
    "search_direct": "search_law",
    "xref": "get_article",
    "read": "read",
}

# Fixed sentences: no variants for failures, refusals and warnings.
ERROR_LABELS: Mapping[StepName, str] = {
    "guard": "Không kiểm tra được câu hỏi",
    "plan": "Không lập được kế hoạch tra cứu",
    "search": "Tra cứu không thành công",
    "evaluate": "Không đánh giá được kết quả tra cứu",
    "calc": "Không tính được",
    "rewrite": "Không diễn đạt lại được câu hỏi",
    "article": "Không đọc được điều luật",
    "search_direct": "Tra cứu không thành công",
    "xref": "Không đọc được điều luật",
    "read": "Không đọc được điều luật",
}
GUARD_BLOCKED_LABEL = "Câu hỏi bị chặn"
GUARD_FLAGGED_LABEL = "Câu hỏi được gắn cờ để kiểm tra thêm"
NOTHING_FOUND_LABEL = "Đã tra cứu xong"

GUARD_CLEAR_DETAIL = "không có vấn đề"
NOTHING_FOUND_DETAIL = "Không tìm thấy điều phù hợp"
PLAN_NONE_NEEDED_DETAIL = "không cần tra cứu"
EVALUATE_ENOUGH_DETAIL = "đủ căn cứ"
EVALUATE_MORE_DETAIL = "cần tra thêm"
OUT_OF_SEARCHES_DETAIL = "đã hết lượt tìm, trả lời với căn cứ hiện có"

# Tool names (see agent.tools.ToolName) to what the calculation is called for the reader.
CALC_NAMES: Mapping[str, str] = {
    "calc_severance": "trợ cấp",
    "calc_overtime": "tiền làm thêm giờ",
    "calc_leave": "ngày nghỉ phép",
}


def found_articles(count: int) -> str:
    """The count as it is written in a label: "5 điều"."""
    return f"{count} điều"


def articles_detail(article_nos: Sequence[int]) -> str:
    """ "Điều 36, Điều 35 và 3 điều khác": the first two are named, the rest counted."""
    if not article_nos:
        return NOTHING_FOUND_DETAIL
    named = [f"Điều {number}" for number in article_nos[:NAMED_ARTICLES]]
    rest = len(article_nos) - len(named)
    if rest > 0:
        return f"{', '.join(named)} và {rest} điều khác"
    return " và ".join(named)


def plan_detail(queries: int) -> str:
    return f"cần tra {queries} lượt" if queries else PLAN_NONE_NEEDED_DETAIL


def evaluate_detail(needs_more: bool) -> str:
    return EVALUATE_MORE_DETAIL if needs_more else EVALUATE_ENOUGH_DETAIL


def masked_personal_info(count: int) -> str:
    return f"đã che {count} thông tin cá nhân"


def shorten_query(text: str, limit: int = QUERY_LABEL_CHARS) -> str:
    """At most `limit` characters, cut at a word end, with an ellipsis when something was cut."""
    text = " ".join(unicodedata.normalize("NFC", text).split())
    if len(text) <= limit:
        return text
    cut = limit if text[limit] == " " else max(text.rfind(" ", 0, limit), 0)
    if cut == 0:
        # One word longer than the limit: cut it, but never between a letter and its accent.
        cut = limit
        while cut > 1 and unicodedata.combining(text[cut]):
            cut -= 1
    return text[:cut].rstrip(" ,;:.-") + ELLIPSIS
