"""Actual document preview text retains ordinary artifact read custody and paging."""

import asyncio
import json

import pytest

from fyralis.app import work_artifacts
from fyralis.app.work_artifacts import WorkArtifactService
from fyralis.connectors.operations.local_formats import (
    DOCX,
    PDF,
    DocumentData,
    DocumentSection,
    render_document,
)
from fyralis.foundation import AccessLabel
from fyralis.product.artifacts import ProductArtifactHttpApp
from tests.tools.test_dispatch import P


@pytest.mark.parametrize("media", [DOCX, PDF], ids=["docx", "pdf"])
def test_original_document_preview_paging_exact_download_and_denial_restore(
    tmp_path, monkeypatch, media
):
    authorized = {"workspace": True, "original": True}
    service = WorkArtifactService(
        {"local": (tmp_path, AccessLabel(tenant_id=P.tenant_id))},
        authorize=lambda principal, resource: principal == P and authorized["workspace"],
        authorize_occurrence=lambda principal, ref: authorized["original"],
    )
    clauses = tuple(
        f"Clause {index:04}: complete required step {index:04}." for index in range(400)
    )
    raw = render_document(
        DocumentData(
            title="Original onboarding guidance",
            sections=(DocumentSection(heading="Required guidance", paragraphs=clauses),),
        ),
        media,
    )
    ref = service.put(P, "source-v1", "local", "onboarding-source", raw, media)
    managed = tmp_path / ".fyralis-managed"
    original_files = {
        str(p.relative_to(managed)): p.read_bytes() for p in managed.rglob("*") if p.is_file()
    }
    extract = work_artifacts.extract_document
    calls = []

    def checked_extract(data, kind):
        calls.append(kind)
        return extract(data, kind)

    monkeypatch.setattr(work_artifacts, "extract_document", checked_extract)
    app = ProductArtifactHttpApp(service, authenticate=lambda headers: P)

    async def get(query="revision=1"):
        sent = []

        async def receive():
            return {"type": "http.request", "body": b""}

        async def send(message):
            sent.append(message)

        await app(
            {
                "type": "http",
                "path": "/artifacts/local/onboarding-source",
                "method": "GET",
                "query_string": query.encode(),
                "headers": [],
            },
            receive,
            send,
        )
        return sent[0]["status"], sent[1]["body"]

    async def journey():
        status, body = await get()
        assert status == 200
        first = json.loads(body)["preview"]
        assert first["ref"] == ref.model_dump(mode="json")
        assert len(first["text"]) == 8000 and first["next_offset"] == 8000
        assert not first["preview_complete"] and first["processing_complete"]
        assert "Original onboarding guidance" in first["text"]
        assert "Clause 0000: complete required step 0000." in first["text"]
        text = first["text"]
        cursor = first["next_offset"]
        while cursor is not None:
            status, body = await get(f"revision=1&offset={cursor}")
            assert status == 200
            page = json.loads(body)["preview"]
            assert page["offset"] == cursor and len(page["text"]) <= 8000
            text += page["text"]
            cursor = page["next_offset"]
        for clause in clauses:
            assert clause in text
        status, body = await get("revision=1&offset=12&limit=47")
        assert status == 200 and json.loads(body)["preview"]["text"] == text[12:59]
        assert (await get("revision=1&limit=8001"))[0] == 422
        assert await get("revision=1&download=1") == (200, raw)
        before = len(calls)
        authorized["workspace"] = False
        assert (await get())[0] == 403
        assert len(calls) == before
        authorized["workspace"] = True
        assert json.loads((await get())[1])["preview"]["text"] == first["text"]
        before = len(calls)
        authorized["original"] = False
        assert (await get())[0] == 403
        assert len(calls) == before
        authorized["original"] = True
        assert json.loads((await get())[1])["preview"]["text"] == first["text"]
        assert await get("revision=1&download=1") == (200, raw)

    asyncio.run(journey())
    assert original_files == {
        str(p.relative_to(managed)): p.read_bytes() for p in managed.rglob("*") if p.is_file()
    }


def test_unknown_binary_preview_retains_fallback_and_custody(tmp_path):
    service = WorkArtifactService(
        {"local": (tmp_path, AccessLabel(tenant_id=P.tenant_id))},
        authorize=lambda principal, resource: principal == P,
    )
    raw = b"\x00\xff\x12opaque bytes"
    ref = service.put(P, "source", "local", "opaque", raw, "application/octet-stream")
    preview = service.preview(P, ref)
    assert preview.text == "Binary artifact; download its exact bytes."
    assert preview.ref == ref and service.read(P, ref) == raw


@pytest.mark.parametrize("case", ["not-docx", "empty-docx", "invalid-docx-xml", "not-pdf"])
def test_malformed_document_preview_has_bounded_error_exact_download_and_explicit_correction(
    tmp_path, case
):
    import io
    import zipfile

    media = PDF if case == "not-pdf" else DOCX
    raw = b"not a document"
    if case in {"empty-docx", "invalid-docx-xml"}:
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            if case == "invalid-docx-xml":
                archive.writestr("[Content_Types].xml", "<Types>")
        raw = stream.getvalue()
    service = WorkArtifactService(
        {"local": (tmp_path, AccessLabel(tenant_id=P.tenant_id))},
        authorize=lambda principal, resource: principal == P,
    )
    original = service.put(P, "malformed", "local", "source", raw, media)
    app = ProductArtifactHttpApp(service, authenticate=lambda headers: P)

    async def get(query):
        sent = []

        async def receive():
            return {"type": "http.request", "body": b""}

        async def send(message):
            sent.append(message)

        await app(
            {
                "type": "http",
                "path": "/artifacts/local/source",
                "method": "GET",
                "query_string": query.encode(),
                "headers": [],
            },
            receive,
            send,
        )
        return sent[0]["status"], sent[1]["body"]

    async def journey():
        assert await get("revision=1") == (422, b'{"error":"invalid_artifact_request"}')
        assert await get("revision=1&download=1") == (200, raw)
        with pytest.raises(ValueError, match=r"preview is unavailable.*Download the original"):
            service.preview(P, original)
        corrected_raw = render_document(
            DocumentData(
                title="Corrected source",
                sections=(DocumentSection(paragraphs=("Confirmed guidance.",)),),
            ),
            media,
        )
        corrected = service.put(
            P, "corrected", "local", "source", corrected_raw, media, expected_revision=1
        )
        assert corrected.logical_revision == 2
        status, response = await get("revision=2")
        assert status == 200 and "Confirmed guidance." in json.loads(response)["preview"]["text"]
        assert await get("revision=1&download=1") == (200, raw)
        assert await get("revision=2&download=1") == (200, corrected_raw)

    asyncio.run(journey())
