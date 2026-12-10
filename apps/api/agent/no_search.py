"""The tool the planner calls for a message that needs no law search: greetings, off topic.

It is not a `Tool`: nothing is run. The reply travels in the arguments, because the model sends
no text next to a tool call and a second call would cost as much again.
"""

import logging
import random
import re
import unicodedata

from pydantic import BaseModel, Field, ValidationError

from ports.llm_client import ToolCall, ToolSpec

logger = logging.getLogger(__name__)

NO_SEARCH_NAME = "no_search_needed"
# Also stored as the run's intent, which is how these turns are counted afterwards.
NO_SEARCH_INTENT = NO_SEARCH_NAME

OFFTOPIC_ADDENDUM = (
    "Nếu tin nhắn chỉ là chào hỏi, cảm ơn, tạm biệt, hỏi bạn là ai/làm được gì, hoặc hoàn toàn "
    "không liên quan Bộ luật Lao động, gọi no_search_needed rồi trả lời trong 1 đến 2 câu, thân "
    "thiện. Không làm giúp việc ngoài phạm vi (không viết mã, không kể chuyện cười, không trả "
    "lời kiến thức chung); thay vào đó gợi 3 đến 4 chủ đề lao động bạn tra cứu được (hợp đồng, "
    "lương, nghỉ phép, chấm dứt hợp đồng, bảo hiểm). Trong câu trả lời đó tuyệt đối không nêu "
    "số điều, khoản hay nội dung quy định cụ thể nào. Với MỌI câu có nội dung liên quan lao "
    "động, dù ngắn hay mơ hồ, KHÔNG gọi no_search_needed mà tra cứu như bình thường. Khi nghi "
    "ngờ thì tra cứu."
)

# What replaces a reply that names law although nothing was read.
SAFE_REPLIES = (
    "Chào bạn, mình chỉ tra cứu Bộ luật Lao động 2019 thôi. Bạn muốn hỏi về hợp đồng lao "
    "động, tiền lương, nghỉ phép hay chấm dứt hợp đồng?",
    "Chuyện này mình xin phép không nhận nhé, sở trường của mình là Bộ luật Lao động 2019. Bạn "
    "cần hỏi về thử việc, lương làm thêm, nghỉ phép hay bảo hiểm không?",
    "Mình sẵn sàng cùng bạn tra Bộ luật Lao động 2019: hợp đồng, tiền lương, nghỉ phép, bảo "
    "hiểm. Bạn đang vướng chuyện nào?",
)
# A numbered article or clause, or a numbered law other than the one the assistant is named for.
_LAW_REFERENCE = re.compile(
    r"\b(?:điều|khoản)\s+(?:số\s+)?\d|\bbộ luật(?: lao động)?(?: số)?\s+(?!2019\b)\d",
    re.IGNORECASE,
)


_COURTESY = (
    r"xin chào|chào|hello|hi|cảm ơn|cám ơn|thank you|thanks|tạm biệt|hẹn gặp lại|goodbye|bye"
)
# Words that may stand around a courtesy without turning it into a question.
_FILLER = r"bạn|mr|đam|nhé|nha|nhiều|lắm|mình|ạ|ơi|ok|oke|dạ|vâng|rồi"
_ONLY_COURTESY = re.compile(rf"(?:(?:{_COURTESY}|{_FILLER})\b\s*)+")


def is_pure_courtesy(message: str) -> bool:
    """A greeting, thanks or goodbye with nothing else in it."""
    words = " ".join(re.findall(r"\w+", unicodedata.normalize("NFC", message).lower()))
    return bool(_ONLY_COURTESY.fullmatch(words)) and bool(re.search(rf"\b(?:{_COURTESY})\b", words))


def safe_reply(reply: str) -> str:
    """The reply, or a fixed one when it names law that was never read."""
    if not _LAW_REFERENCE.search(unicodedata.normalize("NFC", reply)):
        return reply
    # The text is not logged: it may repeat what the user wrote.
    logger.warning("no_search_needed reply named law without a search, replaced")
    return random.choice(SAFE_REPLIES)


class _NoSearchArgs(BaseModel):
    reason: str = Field(description="Lý do ngắn")
    reply: str = Field(min_length=1, description="Câu trả lời ngắn gọn gửi cho người dùng")


NO_SEARCH_SPEC = ToolSpec(
    name=NO_SEARCH_NAME,
    description="Dùng khi tin nhắn không cần tra cứu luật; viết câu trả lời vào `reply`.",
    parameters=_NoSearchArgs.model_json_schema(),
)


def parse_reply(arguments: str) -> str | None:
    """None when the arguments do not fit; the call is then treated as a bad one."""
    try:
        reply = _NoSearchArgs.model_validate_json(arguments).reply.strip()
    except ValidationError:
        return None
    return reply or None


def split_no_search(
    calls: tuple[ToolCall, ...],
) -> tuple[tuple[ToolCall, ...] | None, str | None]:
    """What is left to run, and the reply that ends the turn.

    A search asked for in the same round wins: when in doubt, search. Unreadable arguments
    leave the calls as they are, so the model is told the call was bad.
    """
    others = tuple(call for call in calls if call.name != NO_SEARCH_NAME)
    if others:
        return others, None
    for call in calls:
        if reply := parse_reply(call.arguments):
            return (), reply
    return None, None
