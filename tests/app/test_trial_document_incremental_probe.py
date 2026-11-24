"""Actual V1 producer probes; record success versus acknowledged-route audit rejection."""

import json
from datetime import timedelta

import pytest

from fyralis.app.source_trial import TrialSourceImporterV1
from fyralis.connectors import normalize_document
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import AccessLabel, FrozenClock, PrincipalContext, PrincipalId
from fyralis.ingestion.trial_adapter import adapt_trial_notion_document_v1
from tests.support.app_source_trial_postgres import _spool
from tests.support.ingestion_trial_adapter import notion_observation


@pytest.mark.parametrize("kind", ["metadata-only", "single-changed-section", "published-reimport"])
def test_actual_notion_occurrence_and_published_reimport_contract(
    connection_factory, instant, tmp_path, record_property, kind
):
    old = notion_observation()
    old = old.model_copy(
        update={
            "payload": old.payload.model_copy(
                update={
                    "blocks": (
                        *old.payload.blocks,
                        old.payload.blocks[0].model_copy(
                            update={"block_id": "safety", "text": "Safety"}
                        ),
                        old.payload.blocks[1].model_copy(
                            update={
                                "block_id": "safety-body",
                                "text": "The independent safety baseline is unchanged.",
                            }
                        ),
                    )
                }
            )
        }
    )
    tenant = old.authority_assertion.tenant_id
    viewer = PrincipalContext(tenant_id=tenant, principal_id=PrincipalId("probe"), policy_version=1)
    importer = TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant))
    old_spool = _spool(tmp_path / "old", (old,))
    initial = importer.run((old_spool,), tmp_path / "first.json")
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))

    def ids():
        with connection_factory() as connection:
            return {
                row[0]
                for row in connection.execute(
                    "SELECT evidence_id FROM evidence.items WHERE tenant_id=%s", (str(tenant),)
                )
            }

    def routes():
        with connection_factory() as connection:
            return connection.execute(
                "SELECT evidence_id,status FROM evidence.route_outbox "
                "WHERE tenant_id=%s ORDER BY evidence_id",
                (str(tenant),),
            ).fetchall()

    before_ids = ids()
    before_routes = routes()
    first_doc = normalize_document(
        adapt_trial_notion_document_v1(old, AccessLabel(tenant_id=tenant))
    )
    old_manifest = ledger.document_manifest(
        tenant,
        old.authority_assertion.source_instance_id,
        first_doc.occurrence.document_key,
        viewer,
    )
    assert old_manifest is not None
    assert len(old_manifest.sections) == 2
    error = None
    if kind == "published-reimport":
        claimed = ledger.claim_outbox(tenant, "doc-probe", 100, instant + timedelta(hours=1))
        assert {event.evidence_id for event in claimed} == before_ids
        for event in claimed:
            ledger.acknowledge_outbox(tenant, event.event_id, "doc-probe")
        assert {status for _, status in routes()} == {"published"}
        replay = importer.run((old_spool,), tmp_path / "published-replay.json")
        assert replay.pending_routes == replay.planned_batches == 0
        assert replay.published_evidence_count == replay.evidence_count == 2
        new_doc = first_doc
        manifest = old_manifest
        assert ids() == before_ids
        assert {status for _, status in routes()} == {"published"}
    else:
        updated = old.source_updated_at + timedelta(days=1)
        revision = updated.isoformat(timespec="microseconds")
        blocks = old.payload.blocks
        if kind == "single-changed-section":
            blocks = (*blocks[:-1], blocks[-1].model_copy(update={"text": "Launch in November."}))
        new = old.model_copy(
            update={
                "provider_revision_id": revision,
                "immutable_event_id": f"notion:page-root:{revision}",
                "source_updated_at": updated,
                "payload": old.payload.model_copy(update={"blocks": blocks}),
            }
        )
        new_doc = normalize_document(
            adapt_trial_notion_document_v1(new, AccessLabel(tenant_id=tenant))
        )
        assert new_doc.occurrence.document_key != first_doc.occurrence.document_key
        receipt = importer.run((_spool(tmp_path / "next", (new,)),), tmp_path / "next.json")
        manifest = ledger.document_manifest(
            tenant,
            new.authority_assertion.source_instance_id,
            new_doc.occurrence.document_key,
            viewer,
        )
        assert manifest is not None
        inserted = ids() - before_ids
        assert {section.evidence_id for section in manifest.sections} == inserted
        assert len(inserted) == len(new_doc.sections) == receipt.evidence_count
        assert receipt.pending_routes == receipt.evidence_count
        assert set(before_routes) <= set(routes())
        assert before_ids <= ids()
    assert (
        ledger.document_manifest(
            tenant,
            old.authority_assertion.source_instance_id,
            first_doc.occurrence.document_key,
            viewer,
        )
        == old_manifest
    )
    record_property(
        "v1_document_probe",
        json.dumps(
            {
                "kind": kind,
                "first_local_document_key": first_doc.occurrence.document_key,
                "next_local_document_key": new_doc.occurrence.document_key,
                "first_manifest_evidence": [
                    str(section.evidence_id) for section in old_manifest.sections
                ],
                "next_manifest_evidence": [
                    str(section.evidence_id) for section in manifest.sections
                ],
                "newly_inserted_evidence": sorted(map(str, ids() - before_ids)),
                "unchanged_section_contents": sum(
                    section.content in {original.content for original in first_doc.sections}
                    for section in new_doc.sections
                ),
                "before_routes": before_routes,
                "after_routes": routes(),
                "import_error": error,
                "first_evidence_count": initial.evidence_count,
            }
        ),
    )
