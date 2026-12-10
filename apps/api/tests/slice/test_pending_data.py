"""The committed pending-amendment file agrees with the corpus and the signed law."""

import json
from pathlib import Path

from agent.amendments import AffectedArticle, PendingAmendments, load_pending
from tests.slice.test_amendments import BEFORE

LAWS = Path(__file__).parents[4] / "data/laws"
PENDING_FILE = LAWS / "notes/pending_amendments.json"
OLD_PHRASES = {
    "Điều 1 khoản 16 a": "Bộ Lao động - Thương binh và Xã hội",
    "Điều 1 khoản 16 b": "cơ quan chuyên môn về lao động thuộc Ủy ban nhân dân",
}


def _affected() -> dict[int, AffectedArticle]:
    (law,) = load_pending(PENDING_FILE)
    by_number = {article.article_no: article for article in law.affected_articles}
    assert len(by_number) == len(law.affected_articles)
    return by_number


def _corpus() -> dict[int, str]:
    """Article number to its whole text, with dashes and line breaks normalised."""
    texts: dict[int, str] = {}
    for line in (LAWS / "parsed/articles.jsonl").read_text(encoding="utf-8").splitlines():
        row: dict[str, object] = json.loads(line)
        number = row["article_no"]
        assert isinstance(number, int)
        raw = json.dumps([row["text"], row["clauses"]], ensure_ascii=False)
        texts[number] = " ".join(raw.replace("\\n", " ").replace("–", "-").split())
    return texts


def test_every_entry_is_complete_and_points_at_a_real_article() -> None:
    (law,) = load_pending(PENDING_FILE)
    corpus = _corpus()
    for article in law.affected_articles:
        assert article.article_no in corpus
        assert article.change_types
        assert article.law_refs
        assert article.effective_date == law.effective_date
        # Not checked against the official gazette yet, so the caveat has to stay.
        assert not article.verified


def test_untouched_articles_are_absent_and_repeals_are_listed() -> None:
    affected = _affected()
    assert not {55, 58} & affected.keys()
    assert {92, 119, 133, 205, 211, 214} <= affected.keys()
    assert all(affected[number].change_types == ("bai_bo",) for number in (215, 216))
    assert "bai_bo" in affected[92].change_types


def test_replaced_phrases_exist_in_the_articles_that_list_them() -> None:
    corpus = _corpus()
    for article in _affected().values():
        for point, phrase in OLD_PHRASES.items():
            label = f"điểm {point[-1]} khoản 16 Điều 1"
            if label in article.law_refs:
                assert phrase in corpus[article.article_no], article.article_no


def test_holiday_notice_states_the_new_total() -> None:
    (notice,) = PendingAmendments(load_pending(PENDING_FILE), BEFORE).notices_for([112])
    assert "từ 11 lên 13 ngày" in notice.text
    assert "30/9" in notice.text
