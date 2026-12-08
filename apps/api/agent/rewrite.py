"""Rewrite a colloquial question into the wording of the Labour Code, for retrieval only."""

import hashlib
import logging
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from ports.llm_client import ChatMessage, LLMClient

logger = logging.getLogger(__name__)

RewriteMode = Literal["off", "rewrite", "combined"]
REWRITE_PROMPT_VERSION = "rewrite-v2"
# No examples on purpose: they could only come from questions the eval measures.
REWRITE_PROMPT = """\
Bạn viết lại câu hỏi của người dùng thành một truy vấn tìm kiếm dùng đúng ngôn ngữ của
Bộ luật Lao động Việt Nam.

Quy tắc:
- Thay lời nói thường, từ viết tắt, chữ không dấu bằng thuật ngữ pháp luật lao động.
- Giữ đủ mọi ý và dữ kiện liên quan trong câu hỏi. Không trả lời, không thêm kết luận.
- Giữ nguyên số hiệu văn bản, số điều, số khoản mà người dùng đã nêu trong câu hỏi.
- Không tự thêm số điều, số khoản, số điểm hay số hiệu văn bản nào khác.
- Chỉ in ra truy vấn đã viết lại."""

_LEGAL_NUMBER = re.compile(r"\b(?:điều|khoản|điểm)\s+\d+[a-zđ]?\b", re.IGNORECASE)


class Rewrite(BaseModel):
    key: str
    original: str
    rewritten: str
    # Article or clause numbers the model made up; they are removed from `rewritten`.
    removed_numbers: list[str] = []


def _strip_invented_numbers(original: str, text: str) -> tuple[str, list[str]]:
    """Keep numbers the user wrote (such as a contract clause), remove the others."""
    own = {match.lower() for match in _LEGAL_NUMBER.findall(original)}
    invented = [m for m in _LEGAL_NUMBER.findall(text) if m.lower() not in own]
    for number in invented:
        text = text.replace(number, "")
    return " ".join(text.split()), invented


class QueryRewriter:
    def __init__(self, llm: LLMClient, mode: RewriteMode, cache_dir: Path | None = None) -> None:
        self._llm = llm
        self.mode = mode
        self._file = cache_dir / "rewrites.jsonl" if cache_dir else None
        self._cache = self._load()

    def _load(self) -> dict[str, Rewrite]:
        if self._file is None or not self._file.exists():
            return {}
        lines = self._file.read_text(encoding="utf-8").splitlines()
        entries = [Rewrite.model_validate_json(line) for line in lines if line]
        return {entry.key: entry for entry in entries}

    async def rewrite(self, question: str) -> Rewrite:
        source = f"{REWRITE_PROMPT_VERSION}\n{self._llm.model_id}\n{question}"
        key = hashlib.sha256(source.encode("utf-8")).hexdigest()
        if cached := self._cache.get(key):
            return cached
        response = await self._llm.complete(
            [
                ChatMessage(role="system", content=REWRITE_PROMPT),
                ChatMessage(role="user", content=question),
            ]
        )
        rewritten, removed = _strip_invented_numbers(question, response.text.strip())
        if removed:
            logger.warning("rewrite: removed %d invented legal numbers", len(removed))
        entry = Rewrite(key=key, original=question, rewritten=rewritten, removed_numbers=removed)
        self._remember(entry)
        return entry

    def _remember(self, entry: Rewrite) -> None:
        self._cache[entry.key] = entry
        if self._file:
            self._file.parent.mkdir(parents=True, exist_ok=True)
            with self._file.open("a", encoding="utf-8") as handle:
                handle.write(entry.model_dump_json() + "\n")

    def search_query(self, rewrite: Rewrite) -> str:
        if self.mode == "combined":
            return f"{rewrite.original}\n{rewrite.rewritten}"
        return rewrite.rewritten
