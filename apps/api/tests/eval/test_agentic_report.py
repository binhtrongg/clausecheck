"""Counting get_article calls that read an article the search had not surfaced."""

from eval.runners.agentic_report import from_memory
from eval.runners.report import SearchRecord, ToolCallRecord


def test_only_articles_never_shown_or_cited_count_as_recalled_from_memory() -> None:
    search = SearchRecord(
        tool_calls=[
            ToolCallRecord(name="search_law", argument="q", articles=[1]),
            ToolCallRecord(name="get_article", argument="1", articles=[1]),
            ToolCallRecord(name="get_article", argument="2", articles=[2]),
            ToolCallRecord(name="get_article", argument="9", articles=[9]),
        ],
        planner_calls=1,
        input_tokens=0,
        output_tokens=0,
        stop_reason="enough",
        used_fallback=False,
    )
    # Article 1 cites 2, so reading 2 follows a reference; 9 comes from nowhere.
    assert from_memory(search, {1: [2]}) == (3, 1)
