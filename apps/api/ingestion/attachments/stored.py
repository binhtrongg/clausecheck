"""What is kept of an attachment: its original file and its text, in the FileStore.

Keys are built here only, from ids the server made, so no user input reaches a path. Every key
starts with the owner, so one prefix holds everything of one user.
"""

from collections.abc import Sequence

from pydantic import BaseModel

from ports.file_store import FileStore
from ports.vision_ocr import PageText


def original_key(user_id: str, doc_id: str) -> str:
    return f"users/{user_id}/{doc_id}/original"


def text_key(user_id: str, doc_id: str) -> str:
    return f"users/{user_id}/{doc_id}/text"


def cache_key(user_id: str, sha256: str) -> str:
    """Per user: the same bytes from two people never share a cache entry."""
    return f"users/{user_id}/ocr/{sha256}"


class _StoredPage(BaseModel):
    page_no: int
    text: str


class _StoredText(BaseModel):
    pages: list[_StoredPage]


def estimate_tokens(pages: Sequence[PageText], chars_per_token: float) -> int:
    return round(sum(len(page.text) for page in pages) / chars_per_token)


async def save_pages(files: FileStore, key: str, pages: Sequence[PageText]) -> None:
    stored = _StoredText(pages=[_StoredPage(page_no=p.page_no, text=p.text) for p in pages])
    await files.put(key, stored.model_dump_json().encode())


async def load_pages(files: FileStore, key: str) -> list[PageText] | None:
    """None when there is nothing under the key, for instance after the files were lost."""
    try:
        raw = await files.get(key)
    except KeyError:
        return None
    stored = _StoredText.model_validate_json(raw)
    return [PageText(p.page_no, p.text) for p in stored.pages]


async def delete_document(files: FileStore, doc_id: str, user_id: str, sha256: str) -> None:
    for key in (
        original_key(user_id, doc_id),
        text_key(user_id, doc_id),
        cache_key(user_id, sha256),
    ):
        await files.delete(key)
