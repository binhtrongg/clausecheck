"""Small real files and a wired-up upload service, for the attachment tests."""

import io
from dataclasses import replace
from datetime import UTC, datetime

from PIL import Image

from adapters.fakes.clock import FixedClock
from adapters.fakes.ocr import FakeOCR
from app.auth.subject import Subject
from app.composition import Container, build_container, upload_service
from app.composition.container import api_caps
from app.config import Settings
from app.upload.service import UploadService
from ports.vision_ocr import VisionOCR
from tests.slice.support import quota_service

ALICE = Subject("u_alice", "user")
BOB = Subject("u_bob", "user")
ADDRESS = "203.0.113.7"
START = datetime(2026, 12, 9, 8, tzinfo=UTC)
LONG_TEXT = "Hop dong lao dong thu viec 60 ngay, luong 15000000 dong."


def text_pdf(*pages: str) -> bytes:
    """A PDF with one line of text (ASCII) per page, with a correct cross-reference table."""
    objects: list[bytes] = [b"<< /Type /Catalog /Pages 2 0 R >>"]
    kids = " ".join(f"{3 + 2 * n} 0 R" for n in range(len(pages)))
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode())
    for number, text in enumerate(pages):
        page_id, content_id = 3 + 2 * number, 4 + 2 * number
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {content_id} 0 R "
            f"/Resources << /Font << /F1 {3 + 2 * len(pages)} 0 R >> >> >>".encode()
        )
        stream = f"BT /F1 12 Tf 50 700 Td ({text}) Tj ET".encode()
        objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream))
        assert page_id + 1 == content_id
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n%s\nendobj\n" % (number, body))
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for offset in offsets:
        out.write(b"%010d 00000 n \n" % offset)
    out.write(
        b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    )
    return out.getvalue()


def scanned_pdf() -> bytes:
    """A PDF whose only page is a picture: no text layer."""
    buffer = io.BytesIO()
    Image.new("RGB", (200, 100), "white").save(buffer, format="PDF")
    return buffer.getvalue()


def png(width: int = 20, height: int = 10) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(buffer, format="PNG")
    return buffer.getvalue()


def container_with(
    ocr: VisionOCR | None = None, settings: Settings | None = None
) -> tuple[Container, FixedClock]:
    clock = FixedClock(START)
    container = replace(
        build_container(
            settings or Settings(), api_caps(settings or Settings()), persist_ledger=False
        ),
        vision_ocr=ocr or FakeOCR(),
        clock=clock,
    )
    return container, clock


def service_for(
    container: Container, settings: Settings | None = None, uploads: int = 5
) -> UploadService:
    return upload_service(container, quota_service(uploads), settings or Settings())
