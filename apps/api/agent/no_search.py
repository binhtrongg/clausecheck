"""The tool the planner calls for a message that needs no law search: greetings, off topic.

It is not a `Tool`: nothing is run. The reply travels in the arguments, because the model sends
no text next to a tool call and a second call would cost as much again.
"""

from pydantic import BaseModel, Field, ValidationError

from ports.llm_client import ToolSpec

NO_SEARCH_NAME = "no_search_needed"
# Also stored as the run's intent, which is how these turns are counted afterwards.
NO_SEARCH_INTENT = NO_SEARCH_NAME

OFFTOPIC_ADDENDUM = (
    "Nếu tin nhắn chỉ là chào hỏi, cảm ơn, tạm biệt, hỏi bạn là ai/làm được gì, hoặc hoàn toàn "
    "không liên quan Bộ luật Lao động, gọi no_search_needed rồi trả lời ngắn gọn bằng giọng "
    "thân thiện, nói rõ bạn tra cứu Bộ luật Lao động 2019 và gợi vài chủ đề (hợp đồng, lương, "
    "nghỉ phép, chấm dứt hợp đồng, bảo hiểm). Với MỌI câu có nội dung liên quan lao động, dù "
    "ngắn hay mơ hồ, KHÔNG gọi no_search_needed mà tra cứu như bình thường. Khi nghi ngờ thì "
    "tra cứu."
)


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
