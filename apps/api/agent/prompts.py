"""Prompt of the answer step. It must never contain golden-set questions."""

from collections.abc import Sequence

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


def user_prompt(question: str, articles: Sequence[RetrievedArticle]) -> str:
    context = "\n\n".join(chunk.text for article in articles for chunk in article.chunks)
    return f"Căn cứ:\n{context}\n\nCâu hỏi: {question}"
