"""Amendments that are adopted but not yet in the consolidated text, as notices for the answer.

The consolidated law in the corpus is a snapshot. When a later law is adopted, answers about the
articles it touches may be out of date, so the answer step gets a short notice next to them.
The notice is context only: it is never a citation target, since only articles of the corpus
can be cited.
"""

import logging
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from ports.clock import Clock

logger = logging.getLogger(__name__)

DATE_FORMAT = "%d/%m/%Y"
UNVERIFIED_NOTE = "thông tin từ nguồn thứ cấp, chưa đối chiếu bản chính thức"

ChangeType = Literal["sua_doi", "bo_sung", "bai_bo", "thay_cum_tu"]


class AffectedArticle(BaseModel):
    model_config = ConfigDict(extra="ignore")

    article_no: int
    reason: str
    verified: bool = False
    # Descriptive only: the notice is worded by `reason`, which names the change itself.
    change_types: tuple[ChangeType, ...] = ()
    effective_date: date | None = None
    law_refs: tuple[str, ...] = ()


class PendingAmendment(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    law_number: str
    date_adopted: date
    effective_date: date
    affected_articles: tuple[AffectedArticle, ...]


class _PendingFile(BaseModel):
    model_config = ConfigDict(extra="ignore")

    pending: tuple[PendingAmendment, ...]


@dataclass(frozen=True)
class AmendmentNotice:
    amendment_id: str
    text: str


def load_pending(path: Path) -> tuple[PendingAmendment, ...]:
    return _PendingFile.model_validate_json(path.read_text(encoding="utf-8")).pending


def _status(amendment: PendingAmendment, today: date) -> str:
    adopted = amendment.date_adopted.strftime(DATE_FORMAT)
    effective = amendment.effective_date.strftime(DATE_FORMAT)
    if amendment.effective_date > today:
        return f"thông qua {adopted}, có hiệu lực từ {effective}, chưa nằm trong văn bản hợp nhất"
    # The data has not been moved into the consolidated text yet, so that text is stale.
    return f"có hiệu lực từ {effective}, văn bản hợp nhất trong kho có thể chưa cập nhật"


def _render(amendment: PendingAmendment, hits: list[AffectedArticle], today: date) -> str:
    details = "; ".join(f"Điều {hit.article_no}: {hit.reason}" for hit in hits)
    caveat = "" if all(hit.verified for hit in hits) else f" ({UNVERIFIED_NOTE})"
    return f"Luật {amendment.law_number} ({_status(amendment, today)}) sửa đổi: {details}{caveat}"


class PendingAmendments:
    def __init__(self, amendments: Iterable[PendingAmendment], clock: Clock) -> None:
        self._amendments = tuple(amendments)
        self._clock = clock

    def notices_for(self, article_nos: Iterable[int]) -> tuple[AmendmentNotice, ...]:
        """One notice per amendment that touches any of the given articles."""
        wanted = set(article_nos)
        today = self._clock.now().date()
        notices: list[AmendmentNotice] = []
        for amendment in self._amendments:
            hits = [a for a in amendment.affected_articles if a.article_no in wanted]
            if hits:
                notices.append(AmendmentNotice(amendment.id, _render(amendment, hits, today)))
        if notices:
            logger.info("pending amendments attached: %s", [n.amendment_id for n in notices])
        return tuple(notices)
