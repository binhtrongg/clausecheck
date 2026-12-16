"""Prompt of the plan node. No article numbers or titles, and nothing taken from golden labels."""

from collections.abc import Mapping, Sequence
from typing import Literal

from agent.prompts import chunk_amendment_lines
from retrieval.search import RetrievedArticle

PlanPromptVersion = Literal["plan-v0", "plan-v1", "plan-v2"]

_ROLE = """\
Bạn lập kế hoạch tra cứu Bộ luật Lao động Việt Nam cho câu hỏi của người dùng.
Bạn không trả lời câu hỏi; một bước sau sẽ trả lời từ các điều bạn đã tìm được."""

_TOOL_USE = """\
Cách dùng công cụ:
- Tối đa {max_tool_calls} lần gọi cho cả câu hỏi. Có thể gọi nhiều công cụ trong một lượt.
- Ưu tiên vấn đề chính. Mỗi truy vấn tìm một ý, dùng ngôn ngữ pháp luật lao động.
- Chỉ dùng get_article khi một điều đã tìm được dẫn chiếu tới điều khác cần đọc.
- Khi đã đủ căn cứ, hoặc câu hỏi nằm ngoài Bộ luật Lao động, đừng gọi công cụ nữa;
  chỉ viết "xong"."""

# The versions differ only in this guidance, so that they can be compared (ablation).
_GUIDANCE: dict[PlanPromptVersion, str] = {
    "plan-v0": "",
    "plan-v1": """\
Trước hết xác định vấn đề chính, rồi các câu hỏi phụ cần căn cứ. Các câu hỏi phụ thường gặp:
- hình thức và hiệu lực của hợp đồng, thỏa thuận;
- thủ tục và thời hiệu để đòi quyền lợi khi bên kia không thực hiện;
- thời hạn và nghĩa vụ kèm theo.
Chỉ thêm câu hỏi phụ nào thật sự liên quan tới câu hỏi.""",
    "plan-v2": (
        "Xét cả việc quan hệ lao động có hợp lệ không và thủ tục đòi quyền lợi nếu liên quan."
    ),
}


_CALC_USE = """\
Câu hỏi nào đã nêu số liệu và hỏi số tiền hoặc số ngày thì PHẢI gọi công cụ calc_* với đúng số
liệu người dùng đã nêu; đừng tự tính. Lượt gọi calc_* không tính vào giới hạn tìm kiếm ở trên
(tối đa {max_calc_calls} lần riêng). Thiếu số liệu thì không gọi công cụ tính; vẫn tra điều luật
liên quan."""


def plan_prompt(
    version: PlanPromptVersion,
    max_tool_calls: int,
    with_calc: bool = False,
    max_calc_calls: int = 2,
) -> str:
    parts = (
        _ROLE,
        _GUIDANCE[version],
        _TOOL_USE.format(max_tool_calls=max_tool_calls),
        _CALC_USE.format(max_calc_calls=max_calc_calls) if with_calc else "",
    )
    return "\n\n".join(part for part in parts if part)


NO_CALLS_LEFT = "Đã hết lượt gọi công cụ."
BAD_CALL = "Lời gọi công cụ không hợp lệ."
NOTHING_FOUND = "Không tìm thấy điều nào."
UNKNOWN_IDS = (
    "Không đọc {articles}: chỉ đọc được điều đã có trong kết quả tìm hoặc trong dòng Dẫn tới."
)


def tool_result_text(
    articles: Sequence[RetrievedArticle],
    max_chars: int,
    notes: Mapping[int, str] | None = None,
) -> str:
    """What the planner reads: each article cut short, to keep its context small. A note is
    added after the cut, so that it is never lost."""
    if not articles:
        return NOTHING_FOUND
    texts: list[str] = []
    for article in articles:
        text = "\n".join(chunk.text for chunk in article.chunks)[:max_chars]
        amendments = tuple(
            dict.fromkeys(
                line for chunk in article.chunks for line in chunk_amendment_lines(chunk)[:1]
            )
        )
        extra = [*amendments]
        if note := (notes or {}).get(article.article_no):
            extra.append(note)
        texts.append("\n".join([text, *extra]) if extra else text)
    return "\n\n".join(texts)
