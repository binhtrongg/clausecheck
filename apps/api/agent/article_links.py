"""The agentic way to follow references: search results say where each article leads, and the
planner chooses what to read."""

from collections.abc import Sequence

from agent.tools import MAX_READ_IDS
from retrieval.search import RetrievedArticle
from retrieval.xref import ReferenceGraph

# Appended to the planner prompt; the prompt itself is not changed.
READ_ADDENDUM = (
    'Kết quả tìm có thể kèm dòng "Dẫn tới" nêu các điều mà một điều dẫn chiếu. Khi câu trả lời '
    "có thể phụ thuộc một điều được dẫn tới (điều kiện, ngoại lệ, mức tối thiểu, loại trừ), hãy "
    "gọi read_articles để đọc trước khi kết luận, thay cho get_article. Chỉ đọc điều thật sự "
    "cần, không đọc chỉ vì nó có trong danh sách. read_articles không tính vào giới hạn tìm "
    "kiếm; tối đa {max_calls} lần gọi, mỗi lần không quá "
    f"{MAX_READ_IDS} điều."
)


class ArticleLinks:
    def __init__(self, graph: ReferenceGraph, titles: dict[int, str], *, max_links: int) -> None:
        self._graph = graph
        self._titles = titles
        self._max_links = max_links

    def notes(
        self, found: Sequence[RetrievedArticle], known: set[int]
    ) -> tuple[dict[int, str], tuple[int, ...]]:
        """The line to show under each found article, and the article numbers those lines name.

        `known` are the articles the planner already has; they are not named again.
        """
        notes: dict[int, str] = {}
        named: list[int] = []
        for article in found:
            cited = self._graph.get(article.article_no, ())
            numbers = [no for no in cited if no not in known][: self._max_links]
            if not numbers:
                continue
            links = ", ".join(f"Điều {no} ({self._titles[no]})" for no in numbers)
            notes[article.article_no] = f"Dẫn tới: {links}"
            named += numbers
        return notes, tuple(dict.fromkeys(named))
