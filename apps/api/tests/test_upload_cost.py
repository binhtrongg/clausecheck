"""The money of background reads: booked to the day's total, and held by the daily cap."""

import io
from datetime import date

from PIL import Image

from adapters.fakes.ocr import FakeOCR
from app.composition import Container
from app.config import Settings
from app.upload.service import UploadService
from ports.vision_ocr import PageText
from tests.upload_support import ADDRESS, ALICE, START, container_with, png, service_for

PAGE_COST = 0.02
DAY: date = START.date()


class PaidOCR(FakeOCR):
    """Fake OCR that pays like a provider: checks the caps first, then records its cost."""

    def __init__(self, container_meter: list[Container], fail_after_paying: bool = False) -> None:
        self._holder = container_meter
        self._fail = fail_after_paying
        self.calls = 0

    async def extract(self, data: bytes, mime_type: str) -> list[PageText]:
        meter = self._holder[0].meter
        meter.check(usd=PAGE_COST)
        self.calls += 1
        meter.record(input_tokens=100, cost_usd=PAGE_COST)
        if self._fail:
            raise ConnectionError("provider broke after charging")
        return await super().extract(data, mime_type)


def wired(
    settings: Settings, *, fail_after_paying: bool = False
) -> tuple[Container, UploadService, PaidOCR]:
    holder: list[Container] = []
    ocr = PaidOCR(holder, fail_after_paying)
    container, _ = container_with(ocr, settings)
    holder.append(container)
    return container, service_for(container, settings), ocr


def scanned_pages(count: int) -> bytes:
    buffer = io.BytesIO()
    pictures = [Image.new("RGB", (200, 100), "white") for _ in range(count)]
    pictures[0].save(buffer, format="PDF", save_all=True, append_images=pictures[1:])
    return buffer.getvalue()


async def booked(container: Container) -> float:
    return (await container.repositories.daily_cost.get(DAY)).usd


async def test_the_cost_of_a_read_is_added_to_the_days_total() -> None:
    container, service, ocr = wired(Settings())
    started = await service.accept(ALICE, ADDRESS, "a.png", png())
    await service.wait_idle()
    assert ocr.calls == 1
    assert (await service.status(ALICE, started.doc_id)).status == "ready"
    assert await booked(container) == PAGE_COST


async def test_the_cost_is_booked_even_when_the_read_fails_after_paying() -> None:
    container, service, _ = wired(Settings(), fail_after_paying=True)
    started = await service.accept(ALICE, ADDRESS, "a.png", png())
    await service.wait_idle()
    assert (await service.status(ALICE, started.doc_id)).status == "failed"
    assert await booked(container) == PAGE_COST


async def test_the_daily_cap_counts_chat_and_ocr_together() -> None:
    container, service, ocr = wired(Settings(max_daily_usd=0.05))
    # A chat run already spent 0.04 today; 0.04 + 0.02 is over the cap of 0.05.
    container.meter.record(input_tokens=1, cost_usd=0.04)
    started = await service.accept(ALICE, ADDRESS, "a.png", png())
    await service.wait_idle()
    status = await service.status(ALICE, started.doc_id)
    assert (status.status, status.error_code) == ("failed", "ocr_failed")
    assert ocr.calls == 0 and await booked(container) == 0


async def test_ocr_spend_counts_against_a_later_chat() -> None:
    container, service, _ = wired(Settings(max_daily_usd=0.05))
    for number in range(2):
        await service.accept(ALICE, ADDRESS, f"{number}.png", png(20 + number, 10))
        await service.wait_idle()
    # Two reads used 0.04 of 0.05, so a chat step costing 0.02 is refused.
    try:
        container.meter.check(usd=PAGE_COST)
    except Exception as exc:
        assert type(exc).__name__ == "BudgetExceededError"
    else:
        raise AssertionError("the daily cap did not hold")


async def test_a_document_needing_too_many_ocr_pages_is_refused_before_any_payment() -> None:
    container, service, ocr = wired(Settings(attachment_ocr_max_pages=1))
    started = await service.accept(ALICE, ADDRESS, "scan.pdf", scanned_pages(2))
    await service.wait_idle()
    status = await service.status(ALICE, started.doc_id)
    assert (status.status, status.error_code) == ("failed", "ocr_failed")
    assert ocr.calls == 0 and await booked(container) == 0


async def test_pages_with_a_text_layer_do_not_count_toward_the_ocr_limit() -> None:
    from tests.upload_support import LONG_TEXT, text_pdf

    container, service, ocr = wired(Settings(attachment_ocr_max_pages=1))
    started = await service.accept(ALICE, ADDRESS, "t.pdf", text_pdf(*([LONG_TEXT] * 3)))
    await service.wait_idle()
    assert (await service.status(ALICE, started.doc_id)).status == "ready"
    assert ocr.calls == 0 and await booked(container) == 0
