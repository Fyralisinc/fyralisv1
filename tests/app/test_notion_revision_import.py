"""Captured Notion lifecycle → canonical revisions/identity → selective reads, no models."""

import asyncio
import hashlib
import json
import os
import subprocess
import sys
from datetime import timedelta

import pytest
from pydantic import SecretStr

from fyralis.app.source_trial import (
    TrialImportLimitsV1,
    TrialSourceImporterV1,
    TrialThinkControlsV1,
    TrialThinkNoWorkReceiptV1,
    TrialThinkPlannerV1,
)
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.notion import (
    NotionClientV1,
    normalize_notion_capture_v1,
    normalize_notion_capture_v2,
)
from fyralis.connectors.runtime import TrialFileCustody, TrialObservationSpool
from fyralis.evidence import DocumentEntitlement, EntitlementCapability, EvidenceLedger
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.ingestion import adapt_trial_notion_document_v1
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.retrieval import PostgresRetrieval, RetrievalNotFound, RetrievalStaleSnapshot
from tests.providers.test_goal_context_pagination import connection as native_connection
from tests.retrieval.conftest import principal
from tests.retrieval.test_learning_handoffs import search, snapshot
from tests.support.app_source_trial_postgres import _spool
from tests.support.connectors_notion_trial_acquisition import config, fixture
from tests.support.connectors_source_http import mock_source
from tests.support.native_mcp import client as native_client


def _captured(root, *, revision, legacy=False, deleted=False, body="Current edited detail."):
    page = json.loads(fixture("page.json"))
    page.update(last_edited_time=f"2026-09-{revision:02d}T00:00:00.000Z", archived=deleted)
    responses = [(200, {}, fixture("me.json")), (200, {}, json.dumps(page).encode())]
    if not deleted:
        for name in ["blocks_page_1.json", "blocks_page_2.json", "nested_blocks.json"]:
            raw = fixture(name).replace("Hello café".encode(), body.encode())
            if name == "blocks_page_2.json":
                page_body = json.loads(raw)
                block = page_body["results"][0]
                block["heading_1"] = block.pop("toggle")
                block["type"] = "heading_1"
                raw = json.dumps(page_body).encode()
            responses.append((200, {}, raw))
    capture = TrialFileCustody(root / "capture")
    with mock_source(responses) as (url, _):
        configuration = config(url)
        NotionClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            sleep=lambda _: None,
        ).capture(capture)
    spool = TrialObservationSpool(root / "spool", capture.verify_sealed())
    normalize = normalize_notion_capture_v1 if legacy else normalize_notion_capture_v2
    summary = normalize(capture, configuration, spool)
    spool.seal(skips=summary.skip_reasons, truncations=summary.truncation_reasons)
    return spool


def _counts(connect):
    tables = [
        "evidence.items",
        "evidence.document_revisions",
        "evidence.document_heads",
        "evidence.document_ingest_receipts",
        "objects.objects",
        "objects.object_source_refs",
    ]
    with connect() as connection:
        return {
            name: connection.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
            for name in tables
        }


def _native_section(retrieval, tenant, viewer, frozen, locator):
    def read(arguments):
        return retrieval.read_source_page(
            tenant,
            viewer,
            frozen,
            arguments["source_locator"],
            offset=arguments.get("offset", 0),
        ).model_dump(mode="json")

    with CodexSearchMcpServer(None, learning_pass_tools={"read_learning_source": read}) as server:
        command, environment = native_connection(server)

        async def execute():
            async with native_client(command, environment) as sdk:
                result = await sdk.call_tool(
                    "read_learning_source",
                    {
                        "seed_id": "captured-notion-lifecycle",
                        "source_locator": locator,
                    },
                )
                assert not result.is_error, result
                return result.structured_content

        return asyncio.run(execute())


def test_captured_legacy_upgrade_edit_archive_is_atomic_selective_and_cold_replayable(
    connection_factory,
    postgres_database_url,
    instant,
    tmp_path,
):
    first = _captured(tmp_path / "first", revision=1, legacy=True, body="Original report.")
    importer = TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant))
    one = importer.run((first,), tmp_path / "first.json")
    original_receipt = (tmp_path / "first.json").read_bytes()
    value = first.read_verified()[0]
    tenant = value.authority_assertion.tenant_id
    viewer = principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    old_key = adapt_trial_notion_document_v1(value, AccessLabel(tenant_id=tenant)).document_key
    old = ledger.document_manifest(
        tenant, value.authority_assertion.source_instance_id, old_key, viewer
    )
    assert old and len(old.sections) == 2
    old_snapshot = snapshot(retrieval, tenant)
    old_page = retrieval.read_source_page(
        tenant, viewer, old_snapshot, old.sections[0].source_locator
    )
    assert old_page.total_records == 2  # Immutable V1 block locators intentionally remain exact.
    old_bodies = tuple(e.content for e in old_page.context.evidence)

    changed = _captured(tmp_path / "edit", revision=2, body="Edited complete report.")
    before = _counts(connection_factory)

    def fail(stage):
        if stage == "notion_legacy_superseded":
            raise RuntimeError("Controlled atomic upgrade interruption")

    with pytest.raises(RuntimeError, match="atomic upgrade"):
        TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant), after_stage=fail).run(
            (changed,), tmp_path / "failed.json"
        )
    assert _counts(connection_factory) == before
    assert not (tmp_path / "failed.json").exists()
    two = importer.run((changed,), tmp_path / "edit.json")
    assert two.evidence_count == 2 and two.released_document_routes == 2
    assert two.object_count == one.object_count
    current = ledger.document_manifest(
        tenant, value.authority_assertion.source_instance_id, "notion:page-root", viewer
    )
    assert current and len(current.sections) == 2
    assert (
        ledger.document_manifest(
            tenant, value.authority_assertion.source_instance_id, old_key, viewer
        )
        is None
    )
    current_snapshot = snapshot(retrieval, tenant)
    current_page = retrieval.read_source_page(
        tenant, viewer, current_snapshot, current.sections[0].source_locator
    )
    assert current_page.total_records == 1
    assert "Edited complete report." in current_page.context.evidence[0].content
    assert not set(old_page.evidence_ids) & set(current_page.evidence_ids)
    native = _native_section(
        retrieval, tenant, viewer, current_snapshot, current.sections[0].source_locator
    )
    assert native["total_records"] == 1
    assert native["evidence_ids"] == list(current_page.evidence_ids)
    found = search(retrieval, tenant, current_snapshot, "Original report.")
    assert all("Original report." not in e.content for e in found.context.evidence)
    # New acquisition keeps current entitlement fences. Historical custody does
    # not resurrect body support removed from the current document head.
    with pytest.raises(RetrievalStaleSnapshot):
        retrieval.read_source_page(tenant, viewer, old_snapshot, old.sections[0].source_locator)
    with pytest.raises((RetrievalNotFound, RetrievalStaleSnapshot)):
        tuple(
            retrieval.reauthorize_source_pages(
                tenant, viewer, old_snapshot, (old_page,), historical=True
            )
        )
    old_manifest = ledger.document_manifest(
        tenant,
        value.authority_assertion.source_instance_id,
        old_key,
        viewer,
        revision_key=value.provider_revision_id,
    )
    assert old_manifest
    assert tuple(s.evidence_id for s in old_manifest.sections) == old_page.evidence_ids
    assert old_bodies[0].endswith("Original report.")

    archive = _captured(tmp_path / "archive", revision=3, deleted=True)
    three = importer.run((archive,), tmp_path / "archive.json")
    assert three.evidence_count == three.binding_count == three.pending_routes == 0
    assert (three.evidence_characters, three.trigger_token_upper_bound, three.planned_batches) == (
        0,
        0,
        0,
    )
    assert three.metadata_observation_count == 1 and three.released_document_routes == 1
    assert three.evidence_ids == ()
    assert (
        ledger.document_manifest(
            tenant, value.authority_assertion.source_instance_id, "notion:page-root", viewer
        )
        is None
    )
    gone = snapshot(retrieval, tenant)
    with pytest.raises(RetrievalNotFound):
        retrieval.read_source_page(tenant, viewer, gone, value.source_locator)
    assert not search(retrieval, tenant, gone, "Edited complete report.").context.evidence
    assert not ledger.visible_ids(tenant, tuple((*one.evidence_ids, *two.evidence_ids)), viewer)
    assert ledger.document_manifest(
        tenant,
        value.authority_assertion.source_instance_id,
        old_key,
        viewer,
        revision_key=value.provider_revision_id,
    )
    assert (tmp_path / "first.json").read_bytes() == original_receipt
    final_counts = _counts(connection_factory)
    assert importer.run((archive,), tmp_path / "archive-replay.json") == three
    assert _counts(connection_factory) == final_counts

    script = """
import json,os,psycopg
from pathlib import Path
from scripts.qualify_learning_saved_flow import SQL_PROOF, ReplayCursor, fingerprints
root=Path(os.environ['PROOF_ROOT'])
connect=lambda:psycopg.connect(os.environ['PROOF_DATABASE'],cursor_factory=ReplayCursor)
before=fingerprints(connect)
# Complete canonical replay uses existing receipts and no writer commits. A
# read-only native importer replay would still update duplicate command receipts;
# inspect immutable custody/current and historical manifests instead.
from fyralis.evidence import EvidenceLedger
from fyralis.retrieval import PostgresRetrieval
from tests.retrieval.conftest import principal
from tests.retrieval.test_learning_handoffs import snapshot
tenant='tenant-synthetic';viewer=principal(tenant);ledger=EvidenceLedger(connect)
assert ledger.document_manifest(tenant,'notion:synthetic','notion:page-root',viewer) is None
old=json.loads((root/'cold-input.json').read_text())
manifest=ledger.document_manifest(tenant,'notion:synthetic',old['key'],viewer,revision_key=old['revision'])
assert manifest and len(manifest.sections)==2
retrieval=PostgresRetrieval(connect)
assert not ledger.visible_ids(tenant,tuple(old['all_evidence']),viewer)
assert fingerprints(connect)==before
assert SQL_PROOF.get('write_attempts',0)==0
print(json.dumps({'passed':True,'models':0,'writes':0,'historical_sections':len(manifest.sections),
                  'unchanged_scopes':len(before)}))
"""
    (tmp_path / "cold-input.json").write_text(
        json.dumps(
            {
                "key": old_key,
                "revision": value.provider_revision_id,
                "all_evidence": list((*one.evidence_ids, *two.evidence_ids)),
            }
        )
    )
    cold = subprocess.run(
        (sys.executable, "-c", script),
        check=True,
        text=True,
        capture_output=True,
        env={
            **os.environ,
            "PROOF_DATABASE": postgres_database_url,
            "PROOF_ROOT": str(tmp_path),
            "PGOPTIONS": "-c default_transaction_read_only=on",
            "PYTHONDONTWRITEBYTECODE": "1",
        },
    )
    cold_proof = json.loads(cold.stdout)
    assert cold_proof["passed"] and cold_proof["unchanged_scopes"] >= 140
    assert _counts(connection_factory) == final_counts


def test_first_capture_archive_has_honest_zero_body_receipt_and_no_invented_identity(
    connection_factory,
    instant,
    tmp_path,
):
    archive = _captured(tmp_path / "archive", revision=3, deleted=True)
    importer = TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant))
    result = importer.run((archive,), tmp_path / "archive.json")
    assert result.observation_count == result.metadata_observation_count == 1
    assert result.evidence_count == result.binding_count == result.object_count == 0
    assert result.planned_batches == result.released_document_routes == 0
    assert not result.cohort and result.evidence_ids == ()
    assert importer.run((archive,), tmp_path / "replay.json") == result
    frozen = TrialThinkPlannerV1(connection_factory).freeze(
        tmp_path / "archive.json",
        hashlib.sha256((tmp_path / "archive.json").read_bytes()).hexdigest(),
        TrialThinkControlsV1(assimilation_batch_size=result.assimilation_batch_size),
        tmp_path / "no-work.json",
    )
    assert isinstance(frozen, TrialThinkNoWorkReceiptV1)
    assert frozen.reason == "metadata_only" and frozen.metadata_observation_count == 1
    assert frozen.physical_call_ceiling == frozen.physical_calls == 0


def test_v2_revisions_reuse_sections_and_restore_without_retiring_unrelated_native_page(
    connection_factory,
    instant,
    tmp_path,
):
    first = _captured(tmp_path / "first", revision=1, body="Retained report.")
    importer = TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant))
    one = importer.run((first,), tmp_path / "one.json")
    value = first.read_verified()[0]
    tenant = value.authority_assertion.tenant_id
    viewer = principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    # Same source/page-prefix is deliberately insufficient for retirement.
    other_id = "page-root-prefix"
    other = value.model_copy(
        update={
            "provider_item_id": other_id,
            "immutable_event_id": f"notion:{other_id}:{value.provider_revision_id}",
            "payload": value.payload.model_copy(update={"page_id": other_id}),
            "container_claim": value.container_claim.model_copy(
                update={"reference_value": other_id}
            ),
            "source_locator": "https://notion.invalid/page-root-prefix",
        }
    )
    other_spool = _spool(tmp_path / "other", (other,))
    importer.run((other_spool,), tmp_path / "other.json")
    assert ledger.document_manifest(
        tenant, value.authority_assertion.source_instance_id, f"notion:{other_id}", viewer
    )
    same = _captured(tmp_path / "same", revision=2, body="Retained report.")
    before = _counts(connection_factory)
    two = importer.run((same,), tmp_path / "two.json")
    after = _counts(connection_factory)
    assert two.evidence_count == two.binding_count == two.pending_routes == 0
    assert two.metadata_observation_count == 1 and two.released_document_routes == 0
    assert after["evidence.items"] == before["evidence.items"]
    assert after["objects.objects"] == before["objects.objects"]
    assert ledger.visible_ids(tenant, one.evidence_ids, viewer) == frozenset(one.evidence_ids)
    archived = _captured(tmp_path / "archive", revision=3, deleted=True)
    importer.run((archived,), tmp_path / "archive.json")
    assert ledger.document_manifest(
        tenant, value.authority_assertion.source_instance_id, f"notion:{other_id}", viewer
    )
    restored = _captured(tmp_path / "restore", revision=4, body="Restored complete report.")
    four = importer.run((restored,), tmp_path / "four.json")
    assert four.evidence_count == 2
    current = ledger.document_manifest(
        tenant, value.authority_assertion.source_instance_id, "notion:page-root", viewer
    )
    assert current and current.generation == 4
    retrieval = PostgresRetrieval(connection_factory)
    page = retrieval.read_source_page(
        tenant, viewer, snapshot(retrieval, tenant), current.sections[0].source_locator
    )
    assert page.total_records == 1
    assert "Restored complete report." in page.context.evidence[0].content
    entitlement = DocumentEntitlement(
        capability=EntitlementCapability.UNAVAILABLE,
        observed_at=value.source_updated_at + timedelta(days=10),
    )
    ledger.append_document_entitlement(
        tenant,
        value.authority_assertion.source_instance_id,
        "notion:page-root",
        entitlement,
        "withdraw-current-notion-page",
    )
    with pytest.raises((RetrievalNotFound, RetrievalStaleSnapshot)):
        tuple(
            retrieval.reauthorize_source_pages(
                tenant, viewer, page.snapshot, (page,), historical=True
            )
        )
    ledger.append_document_entitlement(
        tenant,
        value.authority_assertion.source_instance_id,
        "notion:page-root",
        DocumentEntitlement(
            capability=EntitlementCapability.COARSE_ORGANIZATION,
            tenant_visible=True,
            observed_at=value.source_updated_at + timedelta(days=11),
        ),
        "restore-current-notion-page",
    )
    assert tuple(
        retrieval.reauthorize_source_pages(tenant, viewer, page.snapshot, (page,), historical=True)
    ) == (page,)
    assert not ledger.visible_ids(tenant, one.evidence_ids, viewer)
    before_replay = _counts(connection_factory)
    assert importer.run((restored,), tmp_path / "four-replay.json") == four
    assert _counts(connection_factory) == before_replay


def test_incomplete_current_capture_cannot_replace_a_complete_native_head(
    connection_factory,
    instant,
    tmp_path,
):
    from fyralis.connectors.documents import DocumentNormalizationError

    first = _captured(tmp_path / "first", revision=1, body="Complete original.")
    importer = TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant))
    importer.run((first,), tmp_path / "one.json")
    value = first.read_verified()[0]
    updated = value.source_updated_at.replace(day=2)
    revision = updated.isoformat(timespec="microseconds")
    partial = value.model_copy(
        update={
            "provider_revision_id": revision,
            "immutable_event_id": f"notion:{value.payload.page_id}:{revision}",
            "source_updated_at": updated,
            "payload": value.payload.model_copy(update={"truncated": True}),
        }
    )
    spool = _spool(tmp_path / "partial", (partial,))
    before = _counts(connection_factory)
    with pytest.raises(DocumentNormalizationError, match="incomplete"):
        importer.run((spool,), tmp_path / "partial.json")
    assert _counts(connection_factory) == before
    assert not (tmp_path / "partial.json").exists()


def test_captured_archive_upgrades_legacy_identity_without_any_new_body(
    connection_factory,
    instant,
    tmp_path,
):
    first = _captured(tmp_path / "first", revision=1, legacy=True)
    importer = TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant))
    one = importer.run((first,), tmp_path / "first.json")
    original = (tmp_path / "first.json").read_bytes()
    archived = _captured(tmp_path / "archive", revision=2, deleted=True)
    result = importer.run((archived,), tmp_path / "archive.json")
    assert result.evidence_count == result.binding_count == result.pending_routes == 0
    assert result.metadata_observation_count == result.released_document_routes == 1
    assert result.planned_batches == 0
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM evidence.document_heads WHERE is_active"
        ).fetchone() == (0,)
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (
            one.evidence_count,
        )
    assert (tmp_path / "first.json").read_bytes() == original
    assert importer.run((archived,), tmp_path / "again.json") == result


def test_company_snapshot_accepts_explicit_metadata_only_import_without_model_plan(
    connection_factory,
    instant,
    tmp_path,
):
    from fyralis.app.company_sources import import_company_sources

    archive = _captured(tmp_path / "archive", revision=2, deleted=True)
    output = tmp_path / "company.json"
    result = import_company_sources(
        connection_factory,
        (archive,),
        output,
        limits=TrialImportLimitsV1(assimilation_batch_size=2),
        clock=FrozenClock(instant),
    )
    assert result.evidence_count == result.binding_count == 0
    assert result.metadata_observation_count == 1 and result.evidence_ids == ()
    assert (
        import_company_sources(
            connection_factory,
            (archive,),
            output,
            limits=TrialImportLimitsV1(assimilation_batch_size=2),
            clock=FrozenClock(instant),
        )
        == result
    )
    plan = TrialThinkPlannerV1(connection_factory).freeze(
        output,
        hashlib.sha256(output.read_bytes()).hexdigest(),
        TrialThinkControlsV1(assimilation_batch_size=2),
        tmp_path / "company-no-work.json",
    )
    assert isinstance(plan, TrialThinkNoWorkReceiptV1)
    assert plan.reason == "metadata_only" and plan.physical_call_ceiling == 0
