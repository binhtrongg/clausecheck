"""Ask the generator's model for two everyday questions per article, once.

Answers are appended to paraphrases.jsonl and never asked for again. From apps/api:
    PYTHONPATH=.:../.. uv run python -m eval.lookup.paraphrase
"""

import asyncio
import logging
import re
import unicodedata

from pydantic import TypeAdapter, ValidationError

from adapters.providers.usage import UsageMeter
from adapters.system_clock import SystemClock
from app.config import Settings
from app.providers import build_llm
from eval.lookup.articles import Article, is_substantive, load_articles
from eval.lookup.budget import lookup_caps, lookup_settings
from eval.lookup.generate import PARAPHRASES_FILE, Paraphrases, load_paraphrases
from ports.errors import PortError
from ports.llm_client import ChatMessage, CompletionLimits, LimitedLLMClient

logger = logging.getLogger("eval.lookup.paraphrase")

PER_ARTICLE = 2
ATTEMPTS = 2
CONCURRENCY = 6
# Only one article is longer; its start is enough to ask about.
BODY_CHARS = 5000
LIMITS = CompletionLimits(max_output_tokens=300, reasoning_effort="none")
SYSTEM = (
    "Bạn viết câu hỏi để kiểm tra công cụ tra cứu luật lao động. Cho một điều luật, hãy viết "
    f"đúng {PER_ARTICLE} câu hỏi khác nhau, tự nhiên như người lao động hoặc người sử dụng lao "
    "động hỏi bằng lời thường. Mỗi câu phải trả lời được bằng chính nội dung điều đó. Không "
    "nêu số điều, số khoản, không nhắc tên điều luật; hạn chế dùng lại nguyên văn cụm từ trong "
    "tiêu đề. Chỉ trả về một mảng JSON gồm các chuỗi."
)
_NUMBERED = re.compile(r"(?:điều|khoản)\s*\d", re.IGNORECASE)
_STRINGS = TypeAdapter(list[str])


def problems(question: str, title: str) -> list[str]:
    """What is wrong with a generated question. Only a number rules it out in the end."""
    text = unicodedata.normalize("NFC", question).lower()
    found = []
    if _NUMBERED.search(text):
        found.append("nêu số điều hoặc khoản")
    if len(title.split()) >= 3 and title.lower() in text:
        found.append("chép nguyên tiêu đề")
    return found


def _parse(reply: str) -> list[str]:
    start, end = reply.find("["), reply.rfind("]")
    try:
        return _STRINGS.validate_json(reply[start : end + 1])
    except ValidationError:
        return []


async def _ask(llm: LimitedLLMClient, article: Article) -> list[str]:
    """Ask again while a question has a problem, then settle for those without a number."""
    messages = [
        ChatMessage("system", SYSTEM),
        ChatMessage("user", f"Tiêu đề: {article.article_title}\n\n{article.body[:BODY_CHARS]}"),
    ]
    best: list[str] = []
    for _ in range(ATTEMPTS):
        try:
            reply = await llm.complete_limited(messages, LIMITS)
        except PortError as exc:
            logger.warning("article %d: %s", article.article_no, exc)
            continue
        questions = _parse(reply.text)
        clean = [q for q in questions if not problems(q, article.article_title)]
        if len(clean) >= PER_ARTICLE:
            return clean[:PER_ARTICLE]
        allowed = [q for q in questions if not _NUMBERED.search(unicodedata.normalize("NFC", q))]
        # The questions that avoid the title come first.
        allowed.sort(key=lambda q: q not in clean)
        best = max(best, allowed[:PER_ARTICLE], key=len)
        # Temperature is 0, so the second try has to say what was wrong.
        messages += [
            ChatMessage("assistant", reply.text),
            ChatMessage("user", "Có câu nêu số điều, chép tiêu đề hoặc sai định dạng. Viết lại."),
        ]
    return best


async def run(settings: Settings) -> None:
    clock = SystemClock()
    meter = UsageMeter(clock, lookup_caps(settings), settings.usage_ledger_file)
    llm = build_llm(settings, meter, clock)
    if not isinstance(llm, LimitedLLMClient):
        raise SystemExit("the model cannot be told not to reason")
    done = load_paraphrases()
    todo = [a for a in load_articles() if is_substantive(a) and a.article_no not in done]
    slots = asyncio.Semaphore(CONCURRENCY)

    async def one(article: Article) -> None:
        async with slots:
            questions = await _ask(llm, article)
        row = Paraphrases(article=article.article_no, model=llm.model_id, questions=questions)
        with PARAPHRASES_FILE.open("a", encoding="utf-8") as handle:
            handle.write(row.model_dump_json() + "\n")

    await asyncio.gather(*(one(article) for article in todo))
    rows = load_paraphrases()
    logger.info(
        "%d articles, %d questions, %d short; run %.4f USD, session %.4f USD",
        len(rows),
        sum(len(r.questions) for r in rows.values()),
        sum(len(r.questions) < PER_ARTICLE for r in rows.values()),
        meter.run.cost_usd,
        meter.session_usd,
    )


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    asyncio.run(run(lookup_settings(generator_provider="deepseek")))


if __name__ == "__main__":
    main()
