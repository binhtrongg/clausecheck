"""Prompt of the answer step. It must never contain golden-set questions."""

from collections.abc import Sequence

from agent.amendments import AmendmentNotice
from agent.attachments import AttachmentText, attachments_block
from retrieval.search import RetrievedArticle

PROMPT_VERSION = "answer-v1"
REFUSAL_PREFIX = "Không đủ căn cứ"

SYSTEM_PROMPT = f"""\
Bạn trả lời câu hỏi về Bộ luật Lao động Việt Nam, chỉ dựa trên các điều luật được cung cấp.

Quy tắc:
- Mỗi kết luận phải kèm trích dẫn đúng dạng [Điều 25] hoặc [Điều 25, khoản 2].
  Mỗi cặp ngoặc vuông chỉ chứa một điều.
- Chỉ trích dẫn điều và khoản có trong phần căn cứ.
- Nếu câu hỏi nằm ngoài Bộ luật Lao động, hoặc căn cứ không đủ để trả lời,
  mở đầu bằng "{REFUSAL_PREFIX}" và nói ngắn gọn lý do. Không suy đoán.
- Trả lời bằng tiếng Việt, ngắn gọn."""

CITATION_REMINDER = (
    "Câu trả lời trên không có trích dẫn hợp lệ. Viết lại, trích dẫn dạng [Điều N, khoản M] "
    f'theo căn cứ đã cho, hoặc mở đầu bằng "{REFUSAL_PREFIX}".'
)


AMENDMENT_HEADER = (
    "Sửa đổi sắp có hiệu lực hoặc chưa được cập nhật vào căn cứ trên. Đây là thông tin bổ sung, "
    "không phải điều luật hiện hành nên không trích dẫn bằng [Điều N]. Nếu liên quan đến câu hỏi, "
    "nói rõ quy định có thể thay đổi, nêu số hiệu luật và ngày hiệu lực, và giữ nguyên lời "
    "cảnh báo về độ tin cậy của thông tin."
)


def user_prompt(
    question: str,
    articles: Sequence[RetrievedArticle],
    notices: Sequence[AmendmentNotice] = (),
    calculations: Sequence[str] = (),
    attachments: Sequence[AttachmentText] = (),
) -> str:
    context = "\n\n".join(chunk.text for article in articles for chunk in article.chunks)
    prompt = f"Căn cứ:\n{context}"
    if calculations:
        prompt += "\n\n" + "\n\n".join(calculations)
    if notices:
        lines = "\n".join(f"- {notice.text}" for notice in notices)
        prompt += f"\n\n{AMENDMENT_HEADER}\n{lines}"
    if attachments:
        prompt += "\n\n" + attachments_block(attachments)
    return f"{prompt}\n\nCâu hỏi: {question}"
