"""Contract tests shared by every VisionOCR adapter. Add new adapters to ADAPTERS."""

from collections.abc import Callable

import pytest

from adapters.fakes.ocr import FakeOCR
from ports.vision_ocr import VisionOCR

ADAPTERS: list[Callable[[], VisionOCR]] = [FakeOCR]


@pytest.fixture(params=ADAPTERS, ids=["fake"])
def ocr(request: pytest.FixtureRequest) -> VisionOCR:
    factory: Callable[[], VisionOCR] = request.param
    return factory()


async def test_pages_are_numbered_from_one(ocr: VisionOCR) -> None:
    pages = await ocr.extract("hợp đồng".encode(), "text/plain")
    assert pages
    assert [p.page_no for p in pages] == list(range(1, len(pages) + 1))
    assert all(isinstance(p.text, str) for p in pages)
