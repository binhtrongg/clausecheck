"""Prompt of the answer step. It must never contain golden-set questions."""

from collections.abc import Sequence

from agent.amendments import AmendmentNotice
from agent.attachments import AttachmentText, attachments_block
from retrieval.catalog import LawChunk
from retrieval.search import RetrievedArticle

PROMPT_VERSION = "answer-v4"
# Two different refusals. The first is for a lack of grounds in what was retrieved; the second
# is for a request to do something unlawful. They must not be mixed: the first says "I cannot
# tell", the second says "this is against the law".
REFUSAL_PREFIX = "Không đủ căn cứ"
UNLAWFUL_PREFIX = "Không thể hỗ trợ việc này"

# The system message is the same for every question, so that a provider that caches the start
# of a prompt can reuse it. Nothing that varies (a date, a name) may go into it.
SYSTEM_PROMPT = f"""\
Bạn trả lời câu hỏi về Bộ luật Lao động Việt Nam, chỉ dựa trên các điều luật được cung cấp.

Quy tắc:
- Mỗi kết luận phải kèm trích dẫn đúng dạng [Điều 25] hoặc [Điều 25, khoản 2].
  Mỗi cặp ngoặc vuông chỉ chứa một điều.
- Chỉ trích dẫn điều và khoản có trong phần căn cứ.
- Nếu câu hỏi nằm ngoài Bộ luật Lao động, hoặc căn cứ đã tra cứu không đủ để trả lời,
  mở đầu bằng "{REFUSAL_PREFIX}" và nói ngắn gọn lý do. Không suy đoán. Chỉ dùng cụm này
  khi thiếu căn cứ, không dùng cho yêu cầu làm điều trái pháp luật.
- Khi trả lời "{REFUSAL_PREFIX}" vì câu hỏi ngoài phạm vi thì dừng sau lý do (có thể gợi ý
  nơi tra cứu phù hợp). Không kể thêm nội dung từ các điều khác trong phần căn cứ mà câu hỏi
  không hỏi tới.
- Khi căn cứ chỉ trả lời được một phần câu hỏi, không dùng giọng khẳng định tuyệt đối. Nêu rõ
  phần nào đã có căn cứ và phần nào chưa có căn cứ trong phần được cung cấp, rồi dừng ở đó.
- Nếu điều khoản được ghi chú đã sửa đổi (Amended by ..., effective ...) và câu hỏi hỏi về thời
  điểm áp dụng, hiệu lực hoặc lịch sử sửa đổi, hãy nêu rõ tên luật sửa đổi và ngày hiệu lực của
  sửa đổi đó; không lấy ngày hiệu lực chung của Bộ luật (Điều 220) thay cho ngày hiệu lực của
  sửa đổi.
- Nếu người hỏi muốn làm điều trái pháp luật (ví dụ làm giả hợp đồng hoặc khai man để trốn
  đóng hay hưởng bảo hiểm), mở đầu bằng "{UNLAWFUL_PREFIX}", nói ngắn gọn đó là hành vi
  trái pháp luật và không hướng dẫn cách làm. Sau đó chuyển sang quyền của người lao động và
  cách làm đúng luật, kèm trích dẫn nếu có căn cứ.
- Trả lời bằng tiếng Việt, ngắn gọn. Xưng hô "bạn" hoặc không xưng hô; không đoán giới tính
  của người hỏi từ tên hay cách viết.

Định dạng: chỉ dùng markdown giới hạn gồm **chữ đậm**, *chữ nghiêng* và danh sách ngắn
(gạch đầu dòng hoặc đánh số). Không dùng tiêu đề (dòng bắt đầu bằng #), bảng, ảnh, liên kết,
HTML hay khối mã."""

CITATION_REMINDER = (
    "Câu trả lời trên không có trích dẫn hợp lệ. Viết lại, trích dẫn dạng [Điều N, khoản M] "
    f'theo căn cứ đã cho, hoặc mở đầu bằng "{REFUSAL_PREFIX}" nếu căn cứ không đủ.'
)

REFUSAL_PREFIXES = (REFUSAL_PREFIX, UNLAWFUL_PREFIX)


def is_refusal(text: str) -> bool:
    """True for either kind of refusal, which needs no citation."""
    return text.lstrip().startswith(REFUSAL_PREFIXES)


AMENDMENT_HEADER = (
    "Sửa đổi sắp có hiệu lực hoặc chưa được cập nhật vào căn cứ trên. Đây là thông tin bổ sung, "
    "không phải điều luật hiện hành nên không trích dẫn bằng [Điều N]. Nếu liên quan đến câu hỏi, "
    "nói rõ quy định có thể thay đổi, nêu số hiệu luật và ngày hiệu lực, và giữ nguyên lời "
    "cảnh báo về độ tin cậy của thông tin."
)


def chunk_amendment_lines(chunk: LawChunk) -> tuple[str, ...]:
    """Render clause-scope amendment metadata without footnote raw_text."""
    lines: list[str] = []
    for item in chunk.amended_by:
        if item.scope != "clause":
            continue
        dates = ", ".join(dict.fromkeys(item.effective_dates)) or "unknown"
        lines.append(f"Amended by {item.amending_law}, effective {dates}")
    return tuple(lines)


def render_chunk(chunk: LawChunk) -> str:
    """Chunk text followed by any clause-scope amendment lines."""
    notes = chunk_amendment_lines(chunk)
    return "\n".join([chunk.text, *notes]) if notes else chunk.text


def user_prompt(
    question: str,
    articles: Sequence[RetrievedArticle],
    notices: Sequence[AmendmentNotice] = (),
    calculations: Sequence[str] = (),
    attachments: Sequence[AttachmentText] = (),
) -> str:
    context = "\n\n".join(render_chunk(chunk) for article in articles for chunk in article.chunks)
    prompt = f"Căn cứ:\n{context}"
    if calculations:
        prompt += "\n\n" + "\n\n".join(calculations)
    if notices:
        lines = "\n".join(f"- {notice.text}" for notice in notices)
        prompt += f"\n\n{AMENDMENT_HEADER}\n{lines}"
    if attachments:
        prompt += "\n\n" + attachments_block(attachments)
    return f"{prompt}\n\nCâu hỏi: {question}"
