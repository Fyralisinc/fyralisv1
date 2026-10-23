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
