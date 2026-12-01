"""Current provider adapters, canonical owners and exact retrieval must agree."""

import hashlib
import json
from types import SimpleNamespace

import pytest

from fyralis.app.evidence_coordinator import (
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
)
from fyralis.app.ingestion_composition import StaticIngestionCapabilitiesV1
from fyralis.app.jira_ingestion_capability import jira_v3_ingestion_capability
from fyralis.app.jira_installation_authority import PostgresJiraInstallationAuthorityStore
from fyralis.connectors import normalize_jira_resource_page_v3
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCaptureCommandV3,
    RawDeliveryV1,
    capture_raw_page_v3,
    deserialize_raw_capture_message,
    ingestion_topic_v1,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from fyralis.ingestion import IngestionCoordinator, ProducerVersionsV1
from fyralis.retrieval import PostgresRetrieval, RetrievalNotFound
from tests.app.test_jira_v3_ingestion_capability import (
    CAPTURED_AT,
    ROOT,
    _authority,
    _descriptor,
    _EvidenceConsumer,
    seed_jira_v3_capability,
)
from tests.retrieval.conftest import principal


def _native_jira(connection_factory):
    seed_jira_v3_capability(connection_factory)
    authority = _authority()
    page = json.loads(
        (ROOT / "tests/connectors/fixtures/jira/trial_v2/comments_20001_page_1.json").read_bytes()
    )
    page["comments"] = [page["comments"][0]]
    page["total"] = 1
    raw = json.dumps(page).encode()
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    command = RawCaptureCommandV3(
        tenant_id=authority.installation.tenant_id,
        source_instance_id=authority.installation.source_instance_id,
        connector_installation_id=authority.installation.connector_installation_id,
        installation_generation=3,
        capture_id="1123456789abcdef0123456789abcdef",
        captured_at=CAPTURED_AT,
        ingress_kind="jira_poll",
        resource_kind="jira_issue_comments",
        resource_id="project/10001/issue/20001",
        stream_name=ingestion_topic_v1("raw", "jira"),
    )
    capture_raw_page_v3(
        command,
        SimpleNamespace(
            installation_generation=3,
            resource_kind=command.resource_kind,
            resource_id=command.resource_id,
            raw_response=raw,
            raw_digest=hashlib.sha256(raw).hexdigest(),
        ),
        objects=objects,
        broker=broker,
    )
    message = deserialize_raw_capture_message(broker.messages[0])
    versions = ProducerVersionsV1(
        connector_version="jira-governed-v3",
        parser_version="jira-adf-v1",
        normalizer_version="jira-normalizer-v1",
    )
    outputs = normalize_jira_resource_page_v3(
        message,
        raw,
        RawDeliveryV1(
            stream_name=command.stream_name, partition=0, offset=1, message=broker.messages[0]
        ),
        authority=authority,
        producer_versions=versions,
    )
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(CAPTURED_AT))
    cap = jira_v3_ingestion_capability(
        authority_store=PostgresJiraInstallationAuthorityStore(connection_factory),
        producer_versions=versions,
        descriptor_loader=lambda _: _descriptor(),
        coordinator=IngestionCoordinator(connection_factory, ledger, clock=lambda: CAPTURED_AT),
    )
    for i, output in enumerate(outputs):
        consumer = _EvidenceConsumer(
            RawDeliveryV1(
                stream_name=output.stream_name, partition=0, offset=12 + i, message=output.payload
            )
        )
        worker = EvidenceCoordinatorWorker(
            consumer=consumer,
            registry=StaticIngestionCapabilitiesV1((cap,)).evidence_capabilities(),
            non_evidence_store=PostgresPipelineDeliveryStore(
                connection_factory, clock=lambda: CAPTURED_AT
            ),
            cluster_id="jira-v3-provider-free",
        )
        assert worker.process_one().outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    from fyralis.app.source_prethink import ManagedSourcePreThinkWorker
    from tests.app.test_managed_source_prethink_postgres import _healthy_lifecycle

    native = authority.installation
    _healthy_lifecycle(
        connection_factory,
        tenant=native.tenant_id,
        connector=native.connector_installation_id,
        scope="10001",
    )
    worker = ManagedSourcePreThinkWorker(
        connection_factory,
        tenant_id=native.tenant_id,
        source_instance_id=native.source_instance_id,
        connector_installation_id=native.connector_installation_id,
        source_type="jira",
        clock=FrozenClock(CAPTURED_AT),
    )
    for _ in range(2):
        worker.process_one()
    return native.tenant_id


@pytest.mark.parametrize("reference", ["SAFE-1", "jira:issue:20001"])
def test_native_jira_issue_and_comment_reconstruct_from_issued_reference(
    connection_factory, reference
):
    tenant = _native_jira(connection_factory)
    retrieval = PostgresRetrieval(connection_factory)
    reader = principal(tenant, "jira.project:10001")
    # Freeze with the real source compartment, rather than the shared empty-access helper.
    from fyralis.foundation import RunId
    from fyralis.retrieval import BootstrapMode, BootstrapRequest

    cutoff = retrieval.bootstrap(
        tenant,
        reader,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER, scope_id=RunId("native-jira"), question="deployment"
        ),
    ).snapshot
    page = retrieval.read_source_page(tenant, reader, cutoff, reference)
    assert {e.source_locator for e in page.context.evidence} == {
        "jira:issue:20001",
        "jira:issue:20001:comment:30001",
    }
    assert "Rollback rehearsal" in page.context.evidence[1].content
    from fyralis.retrieval import BootstrapMode, SearchAnchorSet, SearchRequest

    exact = retrieval.search(
        tenant,
        reader,
        SearchRequest(
            questions=(f"Read {reference}",),
            snapshot=cutoff,
            anchors=SearchAnchorSet(mode=BootstrapMode.ANSWER),
        ),
    )
    assert "jira:issue:20001" in {e.source_locator for e in exact.results.visible_evidence}
    result, pages = retrieval.search_with_source_pages(
        tenant,
        reader,
        SearchRequest(
            questions=("Review the complete issue",),
            source_reads=(reference,),
            snapshot=cutoff,
            anchors=SearchAnchorSet(mode=BootstrapMode.ANSWER),
        ),
    )
    assert {e.source_locator for p in pages for e in p.context.evidence} == {
        "jira:issue:20001",
        "jira:issue:20001:comment:30001",
    }
    assert result.result_count == 2
    with pytest.raises(RetrievalNotFound):
        retrieval.read_source_page(tenant, reader, cutoff, "SAFE-2")


@pytest.mark.parametrize("source", ["notion", "notion_row", "google_drive"])
def test_native_document_adapter_sections_replay_withdraw_and_restore(connection_factory, source):
    from datetime import timedelta

    from fyralis.app.google_drive_documents import GoogleDriveDocumentProjectionService
    from fyralis.app.notion_documents import NotionDocumentProjectionService
    from fyralis.connectors import (
        adapt_notion_document_capture_v1,
        build_notion_document_capture_inventory_v1,
        normalize_document,
    )
    from fyralis.evidence import EntitlementCapability, RevisionCapability, SourceDescriptor
    from fyralis.foundation import PrincipalContext, PrincipalId, RunId
    from fyralis.objects import ObjectRegistry
    from fyralis.retrieval import BootstrapMode, BootstrapRequest, RetrievalStaleSnapshot

    if source == "notion":
        from tests.connectors.test_notion_document_adapter import AUTHORITY, _capture, _entitlement

        opening, pages, closing = _capture()
        inventory = build_notion_document_capture_inventory_v1(
            opening, pages, closing, installation_generation=2, page_id="page-root"
        )
        adaptation = adapt_notion_document_capture_v1(
            inventory, opening, pages, closing, authority=AUTHORITY, entitlement=_entitlement()
        )
    elif source == "notion_row":
        from tests.connectors.test_notion_data_source_adapter import _adaptation

        adaptation = _adaptation()
    else:
        from tests.connectors.test_google_drive_document_adapter import _adapt, _inputs

        adaptation = _adapt(_inputs())
    occurrence = adaptation.occurrence
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(CAPTURED_AT))
    ledger.register_source(
        SourceDescriptor(
            tenant_id=occurrence.tenant_id,
            source_instance_id=occurrence.source_instance_id,
            descriptor_version=1,
            source_type="notion" if source.startswith("notion") else source,
            semantic_role="company knowledge document",
            authority_notes="native fixture adapter",
            freshness_notes="closed current document",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    reader = PrincipalContext(
        tenant_id=occurrence.tenant_id,
        principal_id=PrincipalId(occurrence.entitlement.allowed_principal_ids[0]),
        compartments=occurrence.access.required_compartments,
        policy_version=1,
    )
    service = (
        NotionDocumentProjectionService(ledger, ObjectRegistry(connection_factory, ledger))
        if source.startswith("notion")
        else GoogleDriveDocumentProjectionService(ledger)
    )
    first = service.project(adaptation, principal=reader, command_id="native-document-1")
    assert service.project(adaptation, principal=reader, command_id="native-document-1") == first
    retrieval = PostgresRetrieval(connection_factory)

    def freeze():
        return retrieval.bootstrap(
            occurrence.tenant_id,
            reader,
            BootstrapRequest(
                mode=BootstrapMode.ANSWER, scope_id=RunId("native-doc"), question="document"
            ),
        ).snapshot

    cutoff = freeze()
    offset = 0
    delivered = []
    while True:
        page = retrieval.read_source_page(
            occurrence.tenant_id, reader, cutoff, occurrence.source_locator, offset=offset
        )
        delivered.extend(page.context.evidence)
        if page.next_offset is None:
            break
        offset = page.next_offset
    expected = normalize_document(occurrence)
    assert [e.content for e in delivered] == [s.content for s in expected.sections]
    assert delivered and [e.section_ordinal for e in delivered] == list(
        range(1, len(delivered) + 1)
    )
    # Exact adapter-derived document entitlement, no direct read-policy SQL edits.
    revoked = occurrence.entitlement.model_copy(
        update={
            "capability": EntitlementCapability.UNAVAILABLE,
            "allowed_principal_ids": (),
            "allowed_group_ids": (),
            "source_acl_version": "native-withdrawal",
            "observed_at": occurrence.entitlement.observed_at + timedelta(seconds=1),
        }
    )
    ledger.append_document_entitlement(
        occurrence.tenant_id,
        occurrence.source_instance_id,
        occurrence.document_key,
        revoked,
        "native-withdraw",
    )
    with pytest.raises(RetrievalStaleSnapshot):
        retrieval.read_source_page(occurrence.tenant_id, reader, cutoff, occurrence.source_locator)
    with pytest.raises(RetrievalNotFound):
        retrieval.read_source_page(
            occurrence.tenant_id, reader, freeze(), occurrence.source_locator
        )
    restored = occurrence.entitlement.model_copy(
        update={
            "source_acl_version": "native-restored",
            "observed_at": occurrence.entitlement.observed_at + timedelta(seconds=2),
        }
    )
    ledger.append_document_entitlement(
        occurrence.tenant_id,
        occurrence.source_instance_id,
        occurrence.document_key,
        restored,
        "native-restore",
    )
    page = PostgresRetrieval(connection_factory).read_source_page(
        occurrence.tenant_id, reader, freeze(), occurrence.source_locator
    )
    assert page.context.evidence[0].content == expected.sections[0].content


def test_native_slack_reply_expands_actual_root_and_pause_fences_reads(connection_factory):
    from fyralis.app.source_prethink import ManagedSourcePreThinkWorker
    from fyralis.connectors import normalize_slack_raw_v3
    from fyralis.foundation import RunId
    from fyralis.retrieval import BootstrapMode, BootstrapRequest, SearchAnchorSet, SearchRequest
    from tests.app import test_slack_v3_ingestion_capability as pipeline
    from tests.app.test_managed_source_prethink_postgres import _healthy_lifecycle

    capabilities, root, _ = pipeline.seed_slack_v3_capability(connection_factory)
    authority = pipeline._authority()
    tenant = authority.tenant_id
    parent = dict(root.root.payload.attributes)["slack_thread_timestamp"]
    raw = json.dumps(
        {
            "ok": True,
            "has_more": False,
            "messages": [
                {
                    "type": "message",
                    "text": "RetrievalAdapterReply marker",
                    "ts": "1704067200.000002",
                    "thread_ts": parent,
                }
            ],
            "response_metadata": {"next_cursor": ""},
        }
    ).encode()
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    command = RawCaptureCommandV3(
        tenant_id=tenant,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=3,
        capture_id="2123456789abcdef0123456789abcdef",
        captured_at=pipeline.CAPTURED_AT,
        ingress_kind="slack_poll",
        resource_kind="slack_thread_replies",
        resource_id=f"channel/C-ALLOWED/thread/{parent}",
        stream_name=ingestion_topic_v1("raw", "slack"),
    )
    capture_raw_page_v3(
        command,
        SimpleNamespace(
            installation_generation=3,
            resource_kind=command.resource_kind,
            resource_id=command.resource_id,
            raw_response=raw,
            raw_digest=hashlib.sha256(raw).hexdigest(),
        ),
        objects=objects,
        broker=broker,
    )
    outputs = normalize_slack_raw_v3(
        deserialize_raw_capture_message(broker.messages[0]),
        raw,
        RawDeliveryV1(
            stream_name=command.stream_name, partition=0, offset=1, message=broker.messages[0]
        ),
        authority=authority,
    )
    for i, output in enumerate(outputs):
        consumer = pipeline._EvidenceConsumer(
            RawDeliveryV1(
                stream_name=output.stream_name, partition=0, offset=13 + i, message=output.payload
            )
        )
        outcome = EvidenceCoordinatorWorker(
            consumer=consumer,
            registry=capabilities.evidence_capabilities(),
            non_evidence_store=PostgresPipelineDeliveryStore(
                connection_factory, clock=lambda: pipeline.CAPTURED_AT
            ),
            cluster_id="slack-v3-provider-free",
        ).process_one()
        assert outcome.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    lifecycle = _healthy_lifecycle(
        connection_factory,
        tenant=tenant,
        connector=authority.connector_installation_id,
        scope="C-ALLOWED",
    )
    worker = ManagedSourcePreThinkWorker(
        connection_factory,
        tenant_id=tenant,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        source_type="slack",
        clock=FrozenClock(pipeline.CAPTURED_AT),
    )
    worker.process_one()
    worker.process_one()
    reader = principal(tenant, "slack.channel:C-ALLOWED")
    retrieval = PostgresRetrieval(connection_factory)
    cutoff = retrieval.bootstrap(
        tenant,
        reader,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("native-slack"),
            question="RetrievalAdapterReply",
        ),
    ).snapshot
    result = retrieval.search(
        tenant,
        reader,
        SearchRequest(
            questions=("RetrievalAdapterReply",),
            snapshot=cutoff,
            anchors=SearchAnchorSet(mode=BootstrapMode.ANSWER),
        ),
    )
    reply = next(e for e in result.results.visible_evidence if "RetrievalAdapterReply" in e.content)
    assert reply.parent_source_locator == root.root.payload.source_locator
    assert root.root.payload.source_locator in {
        e.source_locator for e in result.results.visible_evidence
    }
    lifecycle.pause(installation_generation=3)
    with pytest.raises(RetrievalNotFound):
        retrieval.read_source_page(tenant, reader, cutoff, reply.source_locator)


def test_native_jira_ambiguous_key_corrects_to_exact_locator_without_foreign_comments(
    connection_factory,
):
    from fyralis.foundation import RunId
    from fyralis.retrieval import BootstrapMode, BootstrapRequest, RetrievalHandleError
    from tests.retrieval.conftest import commit_evidence

    tenant = _native_jira(connection_factory)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(CAPTURED_AT))
    commit_evidence(
        ledger,
        tenant,
        source="second-jira",
        item="foreign-issue",
        locator="jira:issue:90001",
        content="Another project issue",
        attributes=(("jira_issue_key", "SAFE-1"),),
    )
    commit_evidence(
        ledger,
        tenant,
        source="second-jira",
        item="foreign-comment",
        locator="jira:issue:20001:comment:99999",
        content="Must not mix source instances",
    )
    reader = principal(tenant, "jira.project:10001")
    retrieval = PostgresRetrieval(connection_factory)
    cutoff = retrieval.bootstrap(
        tenant,
        reader,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("native-jira-ambiguity"),
            question="deployment",
        ),
    ).snapshot
    with pytest.raises(RetrievalHandleError, match="ambiguous"):
        retrieval.read_source_page(tenant, reader, cutoff, "SAFE-1")
    corrected = retrieval.read_source_page(tenant, reader, cutoff, "jira:issue:20001")
    assert {e.source_locator for e in corrected.context.evidence} == {
        "jira:issue:20001",
        "jira:issue:20001:comment:30001",
    }
