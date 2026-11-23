"""Reading -> real document writer -> correction -> authority -> cold receipt replay.

Scripted readings establish mechanics, not autonomous source fidelity or company understanding.
"""

from datetime import timedelta

import pytest

from fyralis.app.media_reading import CliMediaReader
from fyralis.connectors import normalize_document
from fyralis.connectors.media import media_document
from fyralis.evidence import (
    DocumentEntitlement,
    EntitlementCapability,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from fyralis.providers import CodexMediaTransport
from tests.connectors.test_media_reading_core import (
    FakeSpeechTransport,
    audio,
    capture,
    pdf,
    visual_reply,
)
from tests.providers.test_codex_media import fake_media_cli


@pytest.mark.parametrize("family", ["pdf", "audio"])
def test_media_publish_correction_rollback_authority_and_cold_replay(
    family,
    connection_factory,
    instant,
    postgres_database_url,
    tmp_path,
):
    original_bytes = pdf() if family == "pdf" else audio()
    occurrence = capture(original_bytes)
    clock = FrozenClock(instant)
    ledger = EvidenceLedger(connection_factory, clock=clock)
    ledger.register_source(
        SourceDescriptor(
            tenant_id=occurrence.tenant_id,
            source_instance_id=occurrence.source_instance_id,
            descriptor_version=1,
            source_type="synthetic-media-reading",
            semantic_role="fallible derived source reading",
            authority_notes="machine interpretation; uploader is not necessarily speaker",
            freshness_notes="original capture and interpretation dates are separate from events",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    calls = []

    class WriterCli(CodexMediaTransport):
        def read(self, **request):
            calls.append(request)
            reply = visual_reply(2)
            if len(calls) == 2:
                for unit in reply["units"]:
                    unit["fragments"][0]["text"] = unit["fragments"][0]["text"].replace(
                        "12 tonnes", "17 tonnes"
                    )
            return fake_media_cli(tmp_path, reply).read(**request)

    def speech_reply(request):
        calls.append(request)
        value = visual_reply(1)
        if len(calls) == 2:
            value["units"][0]["fragments"][0]["text"] = value["units"][0]["fragments"][0][
                "text"
            ].replace("12 tonnes", "17 tonnes")
        return value

    reader = CliMediaReader(transport=WriterCli(), speech=FakeSpeechTransport(speech_reply))
    first_reading = reader.read(occurrence, original_bytes)
    first_doc = media_document(occurrence, first_reading, revision_order=1)
    first = ledger.append_document_revision(normalize_document(first_doc), "media:first")
    maya = PrincipalContext(
        tenant_id=occurrence.tenant_id,
        principal_id=PrincipalId("maya"),
        compartments=frozenset(),
        policy_version=1,
    )
    assert len(first.inserted_evidence) >= (2 if family == "pdf" else 1)
    assert {
        s.source_locator.rsplit("#", 1)[-1] for s in normalize_document(first_doc).sections
    } == ({"page=1", "page=2"} if family == "pdf" else {occurrence.source_locator})
    for item in first.inserted_evidence:
        assert ledger.get(occurrence.tenant_id, item.evidence_id, maya) is not None
    # A new interpretation version changes supported text without overwriting original bytes.
    second_reading = reader.read(occurrence, original_bytes)
    second_doc = media_document(
        occurrence,
        second_reading,
        revision_order=2,
        predecessor_revision_key=first_doc.revision_key,
    )
    prior = ledger.prior_document_sections(
        occurrence.tenant_id,
        occurrence.source_instance_id,
        first_doc.document_key,
        first_doc.revision_key,
    )
    normalized = normalize_document(second_doc, prior_sections=prior)

    class Crash:
        def hit(self, point):
            if point == "after_document_head_update":
                raise RuntimeError("synthetic crash before commit")

    failing = EvidenceLedger(connection_factory, clock=clock, fault_injector=Crash())
    with pytest.raises(RuntimeError, match="synthetic crash"):
        failing.append_document_revision(normalized, "media:corrected")
    manifest = ledger.document_manifest(
        occurrence.tenant_id, occurrence.source_instance_id, first_doc.document_key, maya
    )
    assert manifest.revision_key == first_doc.revision_key
    second = ledger.append_document_revision(normalized, "media:corrected")
    assert second.changed_sections > 0
    assert second.route_event_id is not None
    assert occurrence.inspection.content_digest == second_doc.raw_content_digest
    assert any("17 tonnes" in e.candidate.content for e in second.inserted_evidence)
    assert all("12 tonnes" not in e.candidate.content for e in second.inserted_evidence)
    # Withdrawal/restoration applies to the actual typed Evidence reader, including old IDs.
    revoked = DocumentEntitlement(
        capability=EntitlementCapability.FINE_GRAINED,
        allowed_principal_ids=(),
        observed_at=occurrence.captured_at + timedelta(seconds=1),
    )
    ledger.append_document_entitlement(
        occurrence.tenant_id,
        occurrence.source_instance_id,
        first_doc.document_key,
        revoked,
        "media:revoke",
    )
    for item in (*first.inserted_evidence, *second.inserted_evidence):
        assert ledger.get(occurrence.tenant_id, item.evidence_id, maya) is None
    restored = DocumentEntitlement.model_validate(
        {
            **occurrence.entitlement.model_dump(),
            "observed_at": occurrence.captured_at + timedelta(seconds=2),
        }
    )
    ledger.append_document_entitlement(
        occurrence.tenant_id,
        occurrence.source_instance_id,
        first_doc.document_key,
        restored,
        "media:restore",
    )
    before = None
    with connection_factory() as connection:
        before = connection.execute(
            "SELECT count(*) FROM evidence.document_route_outbox"
        ).fetchone()
    cold = EvidenceLedger(connection_factory, clock=clock)
    # Stored interpretation can be deserialized, normalized and replayed with no model.
    from fyralis.ingestion import MediaInterpretation

    saved = MediaInterpretation.model_validate_json(second_reading.model_dump_json())
    replay_doc = media_document(
        occurrence, saved, revision_order=2, predecessor_revision_key=first_doc.revision_key
    )
    assert (
        cold.append_document_revision(
            normalize_document(replay_doc, prior_sections=prior), "media:corrected"
        )
        == second
    )
    assert len(calls) == 2
    manifest = cold.document_manifest(
        occurrence.tenant_id, occurrence.source_instance_id, first_doc.document_key, maya
    )
    assert manifest.revision_key == second_doc.revision_key
    with connection_factory() as connection:
        assert (
            connection.execute("SELECT count(*) FROM evidence.document_route_outbox").fetchone()
            == before
        )
    for item in second.inserted_evidence:
        assert cold.get(occurrence.tenant_id, item.evidence_id, maya) is not None
        citation = cold.document_citation(
            occurrence.tenant_id, item.evidence_id, catalog_version=second.catalog_version
        )
        assert citation is not None
