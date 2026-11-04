from datetime import UTC, datetime

from fyralis.connectors.offline_company import (
    PublicWebCaptureConfigV1,
    PublicWebDocumentV1,
    capture_public_web_v1,
    normalize_public_web_v1,
)
from fyralis.connectors.runtime import TrialFileCustody, TrialObservationSpool


class _Response:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, *_args) -> None:
        return None

    def read(self, _limit: int = -1) -> bytes:
        return self._body


def test_public_web_capture_is_sealed_and_normalized_as_a_document(tmp_path, monkeypatch) -> None:
    body = b"""<!doctype html><html><body><nav>Ignore</nav>
    <h1>Alpen milestone</h1><p>The public testnet is live.</p>
    <h2>Research</h2><p>Glock verifies computation on Bitcoin.</p>
    <footer>Ignore this too</footer></body></html>"""
    monkeypatch.setattr(
        "fyralis.connectors.offline_company.urllib.request.urlopen",
        lambda _request, timeout: _Response(body),
    )
    config = PublicWebCaptureConfigV1(
        tenant_id="tenant-alpen",
        source_instance_id="web:alpen-public",
        connector_installation_id="alpen-public-web",
        documents=(
            PublicWebDocumentV1(
                url="https://www.alpen.org/blog/milestone",
                title="Alpen milestone",
                published_at=datetime(2026, 7, 28, tzinfo=UTC),
            ),
        ),
        retrieved_at=datetime(2026, 9, 20, tzinfo=UTC),
    )
    custody = TrialFileCustody(tmp_path / "capture")

    assert capture_public_web_v1(custody, config) == 1
    spool = TrialObservationSpool(tmp_path / "spool", custody.verify_sealed())
    summary = normalize_public_web_v1(custody, spool, config)

    assert summary.captured_records == 1
    assert summary.staged_observations == 1
    assert summary.skips == ()
    [observation] = spool.read_verified()
    assert observation.source_type == "web"
    assert observation.payload.title == "Alpen milestone"
    assert [block.text for block in observation.payload.blocks] == [
        "Alpen milestone",
        "The public testnet is live.",
        "Research",
        "Glock verifies computation on Bitcoin.",
    ]
    assert observation.source_locator == "https://www.alpen.org/blog/milestone"
    assert observation.raw_objects[0].content_length == len(body)


def test_markdown_preserves_heading_bodies_code_and_boundaries():
    import unicodedata

    from fyralis.connectors.offline_company import _markdown_blocks, _web_blocks

    markdown = (
        "## Purpose\nFirst cafe\u0301 line.\n### Design\nSecond line.\n"
        "```python\n# comment\n\nx = 1\n```\n## End\nFinal line."
    )
    blocks, truncated = _markdown_blocks(markdown, "page", 500_000)
    assert not truncated
    assert [(b.kind, b.text) for b in blocks] == [
        ("heading", "Purpose"),
        ("paragraph", "First café line."),
        ("heading", "Design"),
        ("paragraph", "Second line.\n```python\n# comment\n\nx = 1\n```"),
        ("heading", "End"),
        ("paragraph", "Final line."),
    ]
    assert _markdown_blocks(markdown, "page", 500_000) == (blocks, False)
    long = "## Long\n" + "\u03b1" * 180_005
    pieces, truncated = _markdown_blocks(long, "page", 500_000)
    assert "".join(b.text for b in pieces[1:]) == "\u03b1" * 180_005
    assert all(len(b.text) <= 90_000 for b in pieces)
    limited, truncated = _markdown_blocks(long, "page", 100)
    assert truncated
    assert limited[-1].text == unicodedata.normalize("NFC", long)[:100].split("\n", 1)[1]
    # The public-web Markdown fallback uses this same producer.
    assert "Final line." in str(_web_blocks(markdown.encode(), "url"))


def test_offline_notion_capture_preserves_body_and_uses_existing_sections(tmp_path):
    import json
    import zipfile

    from fyralis.connectors.documents import normalize_document
    from fyralis.connectors.offline_company import (
        OfflineSourceConfigV1,
        capture_notion_export_v1,
        normalize_notion_export_v1,
    )
    from fyralis.foundation import AccessLabel, TenantId
    from fyralis.ingestion.trial_adapter import adapt_trial_notion_document_v1

    markdown = (
        "## Purpose\nFirst body.\n### Design\n"
        + "Design detail.\n" * 1500
        + "## Conclusion\nLast body."
    )
    metadata = {
        "id": "374901ba-000f-8000-8533-f5d2590d27d6",
        "title": "Architecture",
        "created_time": "2026-06-03T16:47:00Z",
        "last_edited_time": "2026-07-06T12:06:00Z",
        "url": "https://app.notion.com/p/374901ba000f80008533f5d2590d27d6",
    }
    archive = tmp_path / "export.zip"
    with zipfile.ZipFile(archive, "w") as stream:
        stream.writestr("page/metadata.json", json.dumps(metadata))
        stream.writestr("page/content-api.json", json.dumps({"markdown": markdown}))
    config = OfflineSourceConfigV1(
        tenant_id=TenantId("tenant-alpen"),
        source_instance_id="notion:fixture",
        connector_installation_id="notion-fixture",
    )
    custody = TrialFileCustody(tmp_path / "capture")
    assert capture_notion_export_v1(archive, custody, config) == 1
    spool = TrialObservationSpool(tmp_path / "spool", custody.verify_sealed())
    summary = normalize_notion_export_v1(custody, spool, config, archive_path=archive)
    [value] = spool.read_verified()
    assert summary.staged_observations == 1 and summary.skips == ()
    assert value.normalizer_version == "notion-offline-normalizer-v2"
    occurrence = adapt_trial_notion_document_v1(value, AccessLabel(tenant_id=config.tenant_id))
    assert occurrence.document_key.endswith(":notion-offline-normalizer-v2")
    revision = normalize_document(occurrence)
    assert len(revision.sections) > 3
    assert max(len(s.content) for s in revision.sections) <= 8000
    assert sum(s.content.count("Design detail.") for s in revision.sections) == 1500
    assert "First body." in revision.sections[0].content
    assert "Last body." in revision.sections[-1].content
    assert normalize_document(occurrence) == revision
