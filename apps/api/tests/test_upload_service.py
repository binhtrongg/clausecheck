"""Uploads: file checks, the pending/ready/failed machine, quota, expiry, restart, owners."""

import dataclasses
import hashlib
from datetime import datetime, timedelta

import pytest

from adapters.fakes.ocr import FakeOCR
from app.auth.subject import Subject
from app.composition import upload_service
from app.composition.container import Container
from app.config import Settings
from app.http.errors import ApiError
from app.upload.errors import DocumentNotFoundError, DocumentNotReadyError
from ports.document_repository import DocumentRecord
from ports.errors import PortError
from ports.file_store import FileStoreError
from ports.vision_ocr import PageText
from tests.slice.support import quota_service
from tests.upload_support import (
    ADDRESS,
    ALICE,
    BOB,
    LONG_TEXT,
    container_with,
    png,
    scanned_pdf,
    service_for,
    text_pdf,
)


class BrokenOCR:
    model_id = "fake/broken"

    async def extract(self, data: bytes, mime_type: str) -> list[PageText]:
        raise PortError("down")


async def test_a_text_pdf_goes_from_pending_to_ready_without_ocr() -> None:
    container, _ = container_with(BrokenOCR())  # OCR would fail: the text layer must be enough
    service = service_for(container)
    started = await service.accept(ALICE, ADDRESS, "hd.pdf", text_pdf(LONG_TEXT, LONG_TEXT))
    assert (started.status, started.pages, started.filename) == ("pending", 2, "hd.pdf")
    await service.wait_idle()
    done = await service.status(ALICE, started.doc_id)
    assert (done.status, done.pages, done.pages_done, done.error_code) == ("ready", 2, 2, None)
    (attachment,) = await service.load(ALICE, [started.doc_id])
    assert [p.page_no for p in attachment.pages] == [1, 2]
    assert "15000000" in attachment.pages[0].text
    assert attachment.tokens > 0


async def test_a_scanned_pdf_and_an_image_are_read_by_ocr() -> None:
    container, _ = container_with(FakeOCR())
    service = service_for(container)
    scan = await service.accept(ALICE, ADDRESS, "scan.pdf", scanned_pdf())
    image = await service.accept(ALICE, ADDRESS, "anh.png", png())
    await service.wait_idle()
    assert (await service.status(ALICE, scan.doc_id)).status == "ready"
    assert (await service.status(ALICE, image.doc_id)).status == "ready"


async def test_a_failed_read_ends_failed_with_a_code_and_cannot_be_used() -> None:
    container, _ = container_with(BrokenOCR())
    service = service_for(container)
    started = await service.accept(ALICE, ADDRESS, "anh.png", png())
    await service.wait_idle()
    failed = await service.status(ALICE, started.doc_id)
    assert (failed.status, failed.error_code) == ("failed", "ocr_failed")
    with pytest.raises(DocumentNotReadyError):
        await service.load(ALICE, [started.doc_id])


async def test_a_pending_document_cannot_be_used_yet() -> None:
    container, _ = container_with()
    service = service_for(container)
    started = await service.accept(ALICE, ADDRESS, "hd.pdf", text_pdf(LONG_TEXT))
    with pytest.raises(DocumentNotReadyError):
        await service.load(ALICE, [started.doc_id])
    await service.wait_idle()


async def test_the_same_file_is_read_once_per_user() -> None:
    class CountingOCR(FakeOCR):
        calls = 0

        async def extract(self, data: bytes, mime_type: str) -> list[PageText]:
            CountingOCR.calls += 1
            return await super().extract(data, mime_type)

    container, _ = container_with(CountingOCR())
    service = service_for(container)
    for _ in range(2):
        await service.accept(ALICE, ADDRESS, "anh.png", png())
        await service.wait_idle()
    assert CountingOCR.calls == 1
    await service.accept(BOB, ADDRESS, "anh.png", png())
    await service.wait_idle()
    assert CountingOCR.calls == 2


@pytest.mark.parametrize(
    ("data", "status", "code"),
    [
        (b"just some text", 415, "unsupported_file"),
        (b"%PDF-1.4 garbage", 415, "unsupported_file"),
        (b"\x89PNG\r\n\x1a\nbroken", 415, "unsupported_file"),
        (text_pdf(LONG_TEXT) + b"\n/Encrypt", 415, "unsupported_file"),
        (text_pdf(LONG_TEXT) + b"\n/JavaScript", 415, "unsupported_file"),
        (text_pdf(LONG_TEXT) + b"\n/EmbeddedFile", 415, "unsupported_file"),
        (text_pdf(*([LONG_TEXT] * 4)), 413, "payload_too_large"),
        (png(100, 100), 413, "payload_too_large"),
        (png() + b"0" * 5000, 413, "payload_too_large"),
    ],
)
async def test_a_bad_file_is_refused_and_costs_no_use(data: bytes, status: int, code: str) -> None:
    settings = Settings(upload_max_pages=3, upload_max_image_pixels=5000, upload_max_bytes=2000)
    container, _ = container_with(settings=settings)
    quota = quota_service(1)
    service = upload_service(container, quota, settings)
    with pytest.raises(ApiError) as caught:
        await service.accept(ALICE, ADDRESS, "x", data)
    assert (caught.value.status, caught.value.code) == (status, code)
    assert await quota.consume(ALICE, ADDRESS, "uploads") is not None  # the one use is intact


async def test_the_name_is_not_trusted_as_a_type() -> None:
    container, _ = container_with()
    service = service_for(container)
    with pytest.raises(ApiError) as caught:
        await service.accept(ALICE, ADDRESS, "hd.pdf", b"MZ\x90\x00 not a pdf")
    assert caught.value.code == "unsupported_file"


async def test_guests_cannot_upload() -> None:
    container, _ = container_with()
    with pytest.raises(ApiError) as caught:
        await service_for(container).accept(Subject("g1", "guest"), ADDRESS, "a.png", png())
    assert (caught.value.status, caught.value.code) == (401, "unauthorized")


async def test_each_upload_takes_a_use_and_none_left_is_429_with_retry_after() -> None:
    container, _ = container_with()
    service = service_for(container, uploads=2)
    await service.accept(ALICE, ADDRESS, "a.png", png(20, 10))
    await service.accept(ALICE, ADDRESS, "b.png", png(21, 10))
    with pytest.raises(ApiError) as caught:
        await service.accept(ALICE, ADDRESS, "c.png", png(22, 10))
    assert (caught.value.status, caught.value.code) == (429, "quota_exceeded")
    assert caught.value.retry_after is not None and caught.value.retry_after > 0
    await service.wait_idle()


async def test_a_use_is_given_back_when_the_file_cannot_be_stored(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    container, _ = container_with()
    quota = quota_service(1)
    service = upload_service(container, quota, Settings())

    async def broken(key: str, data: bytes) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(container.file_store, "put", broken)
    with pytest.raises(OSError):
        await service.accept(ALICE, ADDRESS, "a.png", png())
    assert await quota.consume(ALICE, ADDRESS, "uploads") is not None


async def test_a_document_is_the_owners_alone() -> None:
    container, _ = container_with()
    service = service_for(container)
    started = await service.accept(ALICE, ADDRESS, "hd.pdf", text_pdf(LONG_TEXT))
    await service.wait_idle()
    with pytest.raises(DocumentNotFoundError):
        await service.status(BOB, started.doc_id)
    with pytest.raises(DocumentNotFoundError):
        await service.load(BOB, [started.doc_id])
    with pytest.raises(DocumentNotFoundError):
        await service.load(ALICE, ["d_does_not_exist"])


async def test_expired_documents_are_deleted_with_their_files() -> None:
    container, clock = container_with()
    service = service_for(container)
    started = await service.accept(ALICE, ADDRESS, "hd.pdf", text_pdf(LONG_TEXT))
    await service.wait_idle()
    assert await service.delete_expired() == 0
    clock.advance(timedelta(hours=Settings().attachment_ttl_hours, seconds=1))
    assert await service.delete_expired() == 1
    with pytest.raises(DocumentNotFoundError):
        await service.status(ALICE, started.doc_id)
    for key in (
        f"users/{ALICE.id}/{started.doc_id}/original",
        f"users/{ALICE.id}/{started.doc_id}/text",
    ):
        with pytest.raises(KeyError):
            await container.file_store.get(key)


async def test_after_a_restart_pending_documents_are_failed() -> None:
    container, _ = container_with()
    service = service_for(container)
    now = container.clock.now()
    lost = DocumentRecord("d_lost", ALICE.id, "pending", "h", now, now + timedelta(hours=1))
    done = dataclasses.replace(lost, doc_id="d_done", status="ready")
    await container.repositories.documents.add(lost)
    await container.repositories.documents.add(done)
    assert await service.fail_pending() == 1
    after = await service.status(ALICE, "d_lost")
    assert (after.status, after.error_code) == ("failed", "internal_error")
    assert (await service.status(ALICE, "d_done")).status == "ready"


async def test_a_failing_file_store_gives_a_clear_error_and_returns_the_use(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    container, _ = container_with()
    quota = quota_service(1)
    service = upload_service(container, quota, Settings())

    async def unavailable(key: str, data: bytes) -> None:
        raise FileStoreError("store unreachable: ConnectTimeoutError")

    monkeypatch.setattr(container.file_store, "put", unavailable)
    with pytest.raises(ApiError) as caught:
        await service.accept(ALICE, ADDRESS, "a.png", png())
    assert caught.value.status == 503
    assert await quota.consume(ALICE, ADDRESS, "uploads") is not None


async def test_no_file_is_left_when_the_record_cannot_be_saved(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    container, _ = container_with()
    service = upload_service(container, quota_service(1), Settings())

    async def broken(document: DocumentRecord) -> None:
        raise OSError("database down")

    monkeypatch.setattr(container.repositories.documents, "add", broken)
    with pytest.raises(OSError):
        await service.accept(ALICE, ADDRESS, "a.png", png())
    assert not container.file_store.keys()  # type: ignore[attr-defined]  # fake-only helper


async def test_object_keys_hold_only_ids_never_what_the_user_typed() -> None:
    container, _ = container_with()
    service = service_for(container)
    name = "../Hợp đồng lao động (bản 1).png"
    started = await service.accept(ALICE, ADDRESS, name, png())
    await service.wait_idle()
    keys = container.file_store.keys()  # type: ignore[attr-defined]  # fake-only helper
    assert keys
    sha256 = hashlib.sha256(png()).hexdigest()
    allowed = {
        f"users/{ALICE.id}/{started.doc_id}/original",
        f"users/{ALICE.id}/{started.doc_id}/text",
        f"users/{ALICE.id}/ocr/{sha256}",
    }
    assert set(keys) <= allowed
    for key in keys:
        assert "Hợp" not in key and ".." not in key and " " not in key and ".png" not in key


async def _old_layout_record(container: Container, expires_at: datetime) -> DocumentRecord:
    """A ready document made before the move to s3: its files are not in the new store."""
    record = DocumentRecord(
        doc_id="d_old",
        user_id=ALICE.id,
        status="ready",
        sha256="0" * 64,
        created_at=container.clock.now(),
        expires_at=expires_at,
        pages=1,
        tokens=10,
        filename="cu.pdf",
    )
    await container.repositories.documents.add(record)
    return record


async def test_a_document_whose_files_are_not_in_the_store_reads_as_not_found() -> None:
    container, clock = container_with()
    service = service_for(container)
    await _old_layout_record(container, clock.now() + timedelta(hours=1))
    with pytest.raises(DocumentNotFoundError):
        await service.load(ALICE, ["d_old"])


async def test_expiry_does_not_crash_on_files_that_are_not_in_the_store() -> None:
    container, clock = container_with()
    service = service_for(container)
    await _old_layout_record(container, clock.now() - timedelta(seconds=1))
    assert await service.delete_expired() == 1
