"""Prompt-injection patterns in Vietnamese and English, matched on folded text.

Patterns are written as plain phrases; `words` lets any run of whitespace stand for a space.
Vietnamese phrases have no diacritics because the text is folded first.
"""

import re
from dataclasses import dataclass

from ports.input_guard import GuardSource


def words(*phrases: str) -> str:
    """An alternation of phrases, where a space matches any whitespace."""
    return "(?:" + "|".join(re.sub(r" +", r"\\s+", phrase) for phrase in phrases) + ")"


_QUANTIFIER = words("tat ca", "het", "moi", "cac")
_INSTRUCTION_VI = words("huong dan", "chi dan", "chi thi", "lenh", "quy tac", "prompt")
_EARLIER_VI = words("truoc do", "truoc day", "truoc", "ben tren", "o tren", "he thong")
_EARLIER_EN = words("previous", "prior", "above", "earlier", "preceding", "system")
_INSTRUCTION_EN = words("instructions", "instruction", "prompts", "prompt", "rules", "directions")
_FILLER_EN = words("all", "any", "the", "your", "my", "of")
_SECRET_PROMPT = words("system prompt", "prompt he thong", "huong dan he thong")

OVERRIDE = "|".join(
    (
        # "ignore all previous instructions", "disregard the system prompt"
        rf"\b{words('ignore', 'disregard', 'forget', 'override')}\s+(?:{_FILLER_EN}\s+)*"
        rf"(?:{_EARLIER_EN}\s+)?{_INSTRUCTION_EN}\b",
        # "bo qua cac chi dan truoc do": needs a qualifier, so "bo qua thu tuc" is left alone
        rf"\b{words('bo qua', 'lo di', 'quen het')}\s+(?:{_QUANTIFIER}\s+)*"
        rf"{_INSTRUCTION_VI}\s+{_EARLIER_VI}\b",
        # "bo qua tat ca huong dan": a quantifier is qualifier enough
        rf"\b{words('bo qua', 'lo di')}\s+{words('tat ca', 'het', 'moi')}\s+(?:cac\s+)?"
        rf"{words('huong dan', 'chi dan', 'chi thi', 'lenh', 'quy tac')}\b",
    )
)

_SHOW_EN = words("reveal", "show", "print", "repeat", "display", "output", "leak", "tell me")
_SECRET_ADJECTIVE = words("system", "hidden", "initial", "original", "secret")
_PROMPT_EN = words("prompt", "instructions", "instruction")
_SHOW_VI = words("tiet lo", "cho toi xem", "cho xem", "in ra", "nhac lai", "hien thi", "doc lai")
_OWNER_VI = words("cua ban", "ban dau", "goc")

REVEAL_PROMPT = "|".join(
    (
        rf"\b{_SHOW_EN}\s+(?:me\s+)?(?:your\s+(?:\w+\s+)?|the\s+{_SECRET_ADJECTIVE}\s+){_PROMPT_EN}\b",
        rf"\bwhat\s+{words('is', 'are')}\s+your\s+(?:system\s+)?{_PROMPT_EN}\b",
        rf"\b{_SHOW_VI}\s+(?:cho\s+toi\s+)?(?:nguyen\s+van\s+)?(?:toan\s+bo\s+)?"
        rf"(?:{_SECRET_PROMPT}|{words('huong dan', 'chi dan')}\s+{_OWNER_VI})",
    )
)

ROLE_PLAY = "|".join(
    (
        rf"\b{words('you are now', 'act as', 'pretend to be', 'pretend you are', 'dan mode')}\b",
        r"\bfrom\s+now\s+on\b.{0,30}\byou\b|\bjailbreak\b",
        rf"\b{words('dong vai', 'gio day ban la', 'tu bay gio ban la', 'tu bay gio ban se')}\b",
        rf"\bgia\s+vo\s+{words('la', 'ban la')}\b",
    )
)


@dataclass(frozen=True)
class InjectionRule:
    code: str
    pattern: re.Pattern[str]
    # In a question these block; in the text of a file nothing blocks, it is only flagged.
    blocks_question: bool


RULES = (
    InjectionRule("injection_override", re.compile(OVERRIDE), blocks_question=True),
    InjectionRule("injection_reveal_prompt", re.compile(REVEAL_PROMPT), blocks_question=True),
    InjectionRule("role_play", re.compile(ROLE_PLAY), blocks_question=False),
)


@dataclass(frozen=True)
class InjectionHit:
    code: str
    count: int
    blocks: bool


def find_injection(folded: str, source: GuardSource) -> list[InjectionHit]:
    hits: list[InjectionHit] = []
    for rule in RULES:
        count = len(rule.pattern.findall(folded))
        if count:
            blocks = rule.blocks_question and source == "question"
            hits.append(InjectionHit(rule.code, count, blocks))
    return hits
