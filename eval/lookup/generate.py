"""Write the lookup questions. Same articles, paraphrases and seed give the same file.

From apps/api: PYTHONPATH=.:../.. uv run python -m eval.lookup.generate
"""

import random
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from eval.lookup.articles import LOOKUP_DIR, Article, is_substantive, load_articles
from eval.lookup.terms import salient_terms

SEED = 20261211
QUESTIONS_FILE = LOOKUP_DIR / "lookup_questions.jsonl"
PARAPHRASES_FILE = LOOKUP_DIR / "paraphrases.jsonl"
# Share of the unsplit articles with several clauses whose question names a clause.
CLAUSE_SHARE = 0.5
# Longer than this the chunker splits an article by clause, so a clause can be missed.
SPLIT_CHARS = 1800

ARTICLE_FORMS = (
    "Điều {article} quy định gì?",
    "Điều {article} Bộ luật Lao động nói về vấn đề gì?",
    "Cho tôi hỏi nội dung Điều {article}",
    "điều {article} bllđ quy định thế nào",
)
CLAUSE_FORMS = (
    "Khoản {clause} Điều {article} nói gì?",
    "Nội dung khoản {clause} Điều {article} là gì?",
    "Cho tôi hỏi khoản {clause} điều {article} Bộ luật Lao động",
)
TITLE_FORMS = ("{title}", "Quy định về {lower}", "{title} được quy định thế nào?")


class LookupQuestion(BaseModel):
    id: str
    type: Literal["a", "b", "c"]
    kind: Literal["article", "clause", "title", "terms", "paraphrase"]
    question: str
    article: int
    clause: str | None = None


class Paraphrases(BaseModel):
    article: int
    model: str
    questions: list[str]


def _number_question(article: Article, rng: random.Random) -> LookupQuestion:
    named = len(article.clauses) >= 2 and (
        len(article.body) > SPLIT_CHARS or rng.random() < CLAUSE_SHARE
    )
    clause = rng.choice(article.clauses).clause_no if named else None
    form = rng.choice(CLAUSE_FORMS if clause else ARTICLE_FORMS)
    return LookupQuestion(
        id=f"a-{article.article_no:03d}",
        type="a",
        kind="clause" if clause else "article",
        question=form.format(article=article.article_no, clause=clause),
        article=article.article_no,
        clause=clause,
    )


def _title_questions(
    article: Article, terms: Sequence[str], rng: random.Random
) -> list[LookupQuestion]:
    title = article.article_title
    lower = title[0].lower() + title[1:]
    found = [
        LookupQuestion(
            id=f"b-{article.article_no:03d}-title",
            type="b",
            kind="title",
            question=rng.choice(TITLE_FORMS).format(title=title, lower=lower),
            article=article.article_no,
        )
    ]
    if terms:
        found.append(
            LookupQuestion(
                id=f"b-{article.article_no:03d}-terms",
                type="b",
                kind="terms",
                question=", ".join(terms),
                article=article.article_no,
            )
        )
    return found


def build_questions(
    articles: Sequence[Article], paraphrases: Mapping[int, Paraphrases], seed: int = SEED
) -> list[LookupQuestion]:
    rng = random.Random(seed)
    asked = sorted((a for a in articles if is_substantive(a)), key=lambda a: a.article_no)
    terms = salient_terms(articles)
    found: list[LookupQuestion] = []
    for article in asked:
        found.append(_number_question(article, rng))
        found += _title_questions(article, terms[article.article_no], rng)
        written = paraphrases.get(article.article_no)
        found += [
            LookupQuestion(
                id=f"c-{article.article_no:03d}-{position}",
                type="c",
                kind="paraphrase",
                question=text,
                article=article.article_no,
            )
            for position, text in enumerate(written.questions if written else [], start=1)
        ]
    return sorted(found, key=lambda q: q.id)


def load_paraphrases(path: Path = PARAPHRASES_FILE) -> dict[int, Paraphrases]:
    if not path.exists():
        return {}
    lines = path.read_text(encoding="utf-8").splitlines()
    found = [Paraphrases.model_validate_json(line) for line in lines if line.strip()]
    return {row.article: row for row in found}


def load_questions(path: Path = QUESTIONS_FILE) -> list[LookupQuestion]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [LookupQuestion.model_validate_json(line) for line in lines if line.strip()]


def main() -> None:
    found = build_questions(load_articles(), load_paraphrases())
    QUESTIONS_FILE.write_text("".join(q.model_dump_json() + "\n" for q in found), encoding="utf-8")
    counts = {k: sum(q.kind == k for q in found) for k in dict.fromkeys(q.kind for q in found)}
    print(f"{len(found)} questions: {counts}")  # noqa: T201 - the command's output


if __name__ == "__main__":
    main()
