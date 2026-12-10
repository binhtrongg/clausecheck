"""Nothing reaches a provider before the caller accepted the current data notice."""

import httpx
import pytest
from fastapi import FastAPI

from adapters.fakes.activity import InMemoryRunLog
from app.composition.container import Container
from contract.models import Document, Me
from contract.notice import NOTICE_TEXT, NOTICE_VERSION
from tests.consent_support import accept_notice
from tests.http_support import chat_app, client_for
from tests.upload_support import LONG_TEXT, text_pdf

PDF = ("hop-dong.pdf", text_pdf(LONG_TEXT), "application/pdf")


async def _me(client: httpx.AsyncClient) -> Me:
    return Me.model_validate((await client.get("/api/me")).json())


async def _sign_in(client: httpx.AsyncClient) -> None:
    started = await client.get("/api/auth/google/login")
    await client.get(started.headers["location"])


async def _chat(client: httpx.AsyncClient) -> httpx.Response:
    return await client.post("/api/chat", json={"question": "Thử việc?"})


def _refusal(reply: httpx.Response) -> tuple[int, str]:
    return reply.status_code, reply.json()["code"]


def _container(app: FastAPI) -> Container:
    container: Container = app.state.container
    return container


def test_a_changed_notice_must_come_with_a_new_version() -> None:
    # Update both together: callers are only asked again when the version changes.
    assert (NOTICE_VERSION, NOTICE_TEXT) == (
        "2026-12-11",
        "Câu hỏi và file bạn gửi được xử lý bởi DeepSeek (Trung Quốc) và Cloudflare Workers AI "
        "để tạo câu trả lời. Thông tin cá nhân được che trước khi gửi nhưng bạn không nên tải "
        "hợp đồng hoặc giấy tờ thật. Đây là bản demo kỹ thuật, không phải tư vấn pháp lý.",
    )


async def test_chat_is_refused_until_the_notice_is_accepted_and_costs_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = chat_app(monkeypatch)
    async with client_for(app) as client:
        before = await _me(client)
        refused = await _chat(client)
        assert _refusal(refused) == (403, "consent_required")
        assert (await _me(client)).quota == before.quota
        assert (await client.get("/api/conversations")).json()["items"] == []
        await accept_notice(client)
        assert (await _me(client)).consent.accepted is True
        assert (await _chat(client)).status_code == 200


async def test_upload_is_refused_until_the_notice_is_accepted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = chat_app(monkeypatch)
    async with client_for(app) as client:
        await _sign_in(client)
        before = await _me(client)
        refused = await client.post("/api/upload", files={"file": PDF})
        assert _refusal(refused) == (403, "consent_required")
        assert (await _me(client)).quota == before.quota
        await accept_notice(client)
        accepted = await client.post("/api/upload", files={"file": PDF})
        assert accepted.status_code == 202
        assert Document.model_validate(accepted.json()).status == "pending"


async def test_a_new_notice_version_asks_again(monkeypatch: pytest.MonkeyPatch) -> None:
    app = chat_app(monkeypatch)
    async with client_for(app) as client:
        await accept_notice(client)
        cookies = client.cookies
    monkeypatch.setattr("app.composition.services.NOTICE_VERSION", "2099-01-01")
    newer = chat_app(monkeypatch)
    # The same stored consents and the same guest cookie, under the newer notice.
    old_consents = _container(app).repositories.consents
    monkeypatch.setattr(_container(newer).repositories.consents, "get", old_consents.get)
    async with client_for(newer) as client:
        client.cookies = cookies
        me = await _me(client)
        assert (me.consent.notice.version, me.consent.accepted) == ("2099-01-01", False)
        assert _refusal(await _chat(client)) == (403, "consent_required")


async def test_accepting_an_outdated_version_stores_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with client_for(chat_app(monkeypatch)) as client:
        reply = await client.post("/api/consent", json={"notice_version": "2000-01-01"})
        assert _refusal(reply) == (409, "consent_required")
        assert (await _me(client)).consent.accepted is False


@pytest.mark.parametrize("signed_in", [False, True])
async def test_the_acceptance_records_who_which_version_and_when(
    monkeypatch: pytest.MonkeyPatch, signed_in: bool
) -> None:
    app = chat_app(monkeypatch)
    async with client_for(app) as client:
        if signed_in:
            await _sign_in(client)
        await accept_notice(client)
        await _chat(client)
    container = _container(app)
    run_log = container.repositories.run_log
    assert isinstance(run_log, InMemoryRunLog)
    (run,) = run_log.runs.values()
    consent = await container.repositories.consents.get(run.subject_id, NOTICE_VERSION)
    assert consent is not None
    assert consent.subject_kind == ("user" if signed_in else "guest")
    assert consent.accepted_at <= container.clock.now()


async def test_signing_in_asks_the_account_even_if_the_guest_accepted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with client_for(chat_app(monkeypatch)) as client:
        await accept_notice(client)
        await _sign_in(client)
        assert (await _me(client)).consent.accepted is False
