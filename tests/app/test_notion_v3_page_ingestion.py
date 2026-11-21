from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from fyralis.app.commands import RuntimeRole
from fyralis.app.notion_aggregate_composition import (
    build_persisted_notion_aggregate_capability,
)
from fyralis.app.notion_aggregate_worker import (
    NotionAggregateDeliveryStatusV1,
    NotionAggregateWorker,
    PostgresNotionAcquisitionInstallationLoader,
    compose_notion_aggregate_role_process,
)
from fyralis.app.notion_documents import NotionDocumentProjectionService
from fyralis.app.notion_ingestion import NotionPageIngestionService
from fyralis.app.notion_installation_authority import (
    PostgresNotionInstallationAuthorityStore,
    notion_authority_digest_v1,
)
from fyralis.app.notion_single_operator_authorization import (
    NotionSingleOperatorAuthorizationV1,
    PostgresNotionSingleOperatorAuthorizationStore,
)
from fyralis.connectors.notion import (
    NotionInstallationAuthorityV1,
    NotionTrustedPageV1,
    notion_acquisition_installation_v1,
)
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    DurableDeliveryReceiptV1,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawCaptureCommandV3,
    RawDeliveryV1,
    capture_and_advance_raw_page_v3,
)
from fyralis.evidence import (
    DocumentEntitlement,
    EntitlementCapability,
    EvidenceLedger,
)
from fyralis.foundation import AccessLabel, FrozenClock, PrincipalContext, PrincipalId, TenantId
from fyralis.ingestion import AuthorityAssertionV1
from fyralis.objects import ObjectRegistry

FIXTURES = Path(__file__).parents[1] / "connectors" / "fixtures" / "notion" / "trial_v1"
NOW = datetime(2026, 11, 3, 12, 0, tzinfo=UTC)


class _AggregateConsumer:
    def __init__(self, delivery: RawDeliveryV1, *, fail_commit: bool = False) -> None:
        self.delivery: RawDeliveryV1 | None = delivery
        self.commits: list[DurableDeliveryReceiptV1] = []
        self.fail_commit = fail_commit

    def poll(self) -> RawDeliveryV1 | None:
        delivery, self.delivery = self.delivery, None
        return delivery

    def commit_durable(self, receipt: DurableDeliveryReceiptV1) -> None:
        if self.fail_commit:
            raise RuntimeError("synthetic Notion aggregate offset commit failed")
        self.commits.append(receipt)


def _aggregate_environment() -> dict[str, str]:
    return {
        "FYRALIS_ROLE": RuntimeRole.EVIDENCE_COORDINATOR.value,
        "FYRALIS_RELEASE_VERSION": "0.1.0",
        "FYRALIS_ROLE_ENABLED": "true",
        "FYRALIS_SOURCE_INTAKE_ENABLED": "false",
        "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
        "FYRALIS_THINK_ENABLED": "false",
        "FYRALIS_DATABASE_CONNECTIONS_PER_POD": "1",
    }


def test_latest_v3_page_family_projects_once_through_existing_aggregate_transaction(
    connection_factory,
    tenant,
) -> None:
    authority = NotionInstallationAuthorityV1(
        enabled=True,
        tenant_id=tenant,
        source_instance_id="notion:synthetic",
        connector_installation_id="notion-installation-synthetic",
        installation_generation=2,
        workspace_id="notion-workspace-synthetic",
        selected_pages=(
            NotionTrustedPageV1(
                page_id="page-root",
                display_name="Synthetic root",
                access=AccessLabel(
                    tenant_id=tenant,
                    required_compartments=frozenset({"notion.page:page-root"}),
                ),
            ),
        ),
    )
    installation = notion_acquisition_installation_v1(
        authority,
        authority_digest=notion_authority_digest_v1(authority),
        credential_reference="secret://synthetic/notion/token",
    )
    state = PostgresAcquisitionState(connection_factory)
    state.register_installation(installation, now=NOW)
    authority_store = PostgresNotionInstallationAuthorityStore(connection_factory)
    authority_store.record(authority, recorded_at=NOW)
    authorization_store = PostgresNotionSingleOperatorAuthorizationStore(connection_factory)
    authorization_store.record(
        NotionSingleOperatorAuthorizationV1(
            tenant_id=tenant,
            source_instance_id=authority.source_instance_id,
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            authority_kind="pages",
            resource_id="page-root",
            principal_id=PrincipalId("notion-reader"),
            policy_version=1,
            observed_at=NOW,
        ),
        authority=authority,
    )
    resources = {
        resource_id: AcquisitionResourceV1(
            tenant_id=tenant,
            source_instance_id=authority.source_instance_id,
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            resource_id=resource_id,
            lane=AcquisitionLaneV1.LIVE,
        )
        for resource_id in (
            "page/page-root/metadata",
            "page/page-root/depth/1/block/page-root",
            "page/page-root/depth/2/block/block-child",
        )
    }
    for resource in resources.values():
        state.register_resource(resource, now=NOW)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    def capture(
        resource_id: str,
        fixture: str | None,
        resource_kind: str,
        *,
        index: int,
        cursor_after: str | None = None,
        complete: bool = True,
        raw_override: bytes | None = None,
    ) -> None:
        observed_at = NOW + timedelta(microseconds=index)
        lease = state.acquire_next_lease(
            installation,
            owner_id=f"notion-page-{index}",
            now=observed_at,
            ttl=timedelta(minutes=1),
            resource_id=resource_id,
        )
        if raw_override is None:
            assert fixture is not None
            raw = (FIXTURES / fixture).read_bytes()
        else:
            raw = raw_override
        metadata = json.loads(raw)
        metadata["request_id"] = f"00000000-0000-4000-8000-{index:012d}"
        raw = json.dumps(metadata, sort_keys=True, separators=(",", ":")).encode()
        capture_and_advance_raw_page_v3(
            state,
            installation,
            lease,
            RawCaptureCommandV3(
                tenant_id=tenant,
                source_instance_id=authority.source_instance_id,
                connector_installation_id=authority.connector_installation_id,
                installation_generation=authority.installation_generation,
                capture_id=hashlib.sha256(f"{resource_id}:{index}".encode()).hexdigest()[:32],
                captured_at=observed_at,
                ingress_kind="notion_poll",
                resource_kind=resource_kind,
                resource_id=resource_id,
                stream_name="fyralis.v1.raw.notion",
            ),
            SimpleNamespace(
                installation_generation=authority.installation_generation,
                raw_response=raw,
                raw_digest=hashlib.sha256(raw).hexdigest(),
            ),
            cursor_after=cursor_after,
            cycle_complete=complete,
            next_eligible_at=observed_at + timedelta(microseconds=1),
            objects=objects,
            broker=broker,
            now=observed_at,
        )
        state.release_lease(installation, lease, now=observed_at)

    opening_before_edit = (
        (FIXTURES / "page.json")
        .read_bytes()
        .replace(b"2026-09-01T00:00:00.000Z", b"2026-08-31T00:00:00.000Z")
    )
    capture(
        "page/page-root/metadata",
        None,
        "notion_page_metadata",
        index=0,
        raw_override=opening_before_edit,
    )
    capture(
        "page/page-root/depth/1/block/page-root",
        "blocks_page_1.json",
        "notion_block_children",
        index=1,
        cursor_after="blocks-next",
        complete=False,
    )
    capture(
        "page/page-root/depth/1/block/page-root",
        "blocks_page_2.json",
        "notion_block_children",
        index=2,
    )
    capture(
        "page/page-root/depth/2/block/block-child",
        "nested_blocks.json",
        "notion_block_children",
        index=3,
    )
    capture("page/page-root/metadata", "page.json", "notion_page_metadata", index=4)

    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(NOW + timedelta(seconds=1)))
    principal = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("notion-reader"),
        compartments=frozenset({"notion.page:page-root"}),
        policy_version=1,
    )
    service = NotionPageIngestionService(
        acquisition=state,
        objects=objects,
        evidence=evidence,
        projection=NotionDocumentProjectionService(
            evidence,
            ObjectRegistry(
                connection_factory,
                evidence,
                clock=FrozenClock(NOW + timedelta(seconds=1)),
            ),
        ),
    )
    entitlement = DocumentEntitlement(
        capability=EntitlementCapability.FINE_GRAINED,
        allowed_principal_ids=("notion-reader",),
        source_acl_version="notion-page-root-acl-v1",
        observed_at=NOW + timedelta(seconds=1),
    )

    capability = build_persisted_notion_aggregate_capability(
        connection_factory,
        objects=objects,
        clock=FrozenClock(NOW + timedelta(seconds=1)),
    )
    assertion = AuthorityAssertionV1(
        tenant_id=tenant,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        source_type="notion",
    )
    closing_delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.notion",
        partition=0,
        offset=4,
        message=broker.messages[4],
    )
    changed_consumer = _AggregateConsumer(closing_delivery)
    changed = NotionAggregateWorker(
        changed_consumer,
        PostgresNotionAcquisitionInstallationLoader(connection_factory),
        capability,
    ).process_one()
    assert changed.status is NotionAggregateDeliveryStatusV1.NOT_READY
    assert changed.projection_count == 0
    assert [receipt.outcome for receipt in changed_consumer.commits] == ["NO_ROUTE_COMPLETE"]
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM evidence.document_revisions"
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM evidence.document_route_outbox"
        ).fetchone() == (0,)
    # The next regular captured family starts at the prior closing fence and seals one stable
    # provider revision. No cursor reset, fabricated timestamp or provider reread is required.
    capture(
        "page/page-root/depth/1/block/page-root",
        "blocks_page_1.json",
        "notion_block_children",
        index=5,
        cursor_after="blocks-next",
        complete=False,
    )
    capture(
        "page/page-root/depth/1/block/page-root",
        "blocks_page_2.json",
        "notion_block_children",
        index=6,
    )
    capture(
        "page/page-root/depth/2/block/block-child",
        "nested_blocks.json",
        "notion_block_children",
        index=7,
    )
    capture("page/page-root/metadata", "page.json", "notion_page_metadata", index=8)
    closing_delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.notion", partition=0, offset=8, message=broker.messages[8]
    )
    with connection_factory() as connection:
        empty_counts = (
            connection.execute("SELECT count(*) FROM evidence.items").fetchone(),
            connection.execute("SELECT count(*) FROM evidence.append_receipts").fetchone(),
        )
    assert empty_counts == ((0,), (0,))
    close_count = 0

    def close() -> None:
        nonlocal close_count
        close_count += 1

    failed_consumer = _AggregateConsumer(closing_delivery, fail_commit=True)
    failed_process = compose_notion_aggregate_role_process(
        _aggregate_environment(),
        consumer=failed_consumer,
        installation_loader=PostgresNotionAcquisitionInstallationLoader(connection_factory),
        capability=capability,
        shutdown_requested=lambda: False,
        idle_wait=lambda: None,
        readiness=lambda: True,
        close=close,
    )
    with pytest.raises(RuntimeError, match="aggregate offset commit failed"):
        failed_process.run()
    assert failed_consumer.commits == []
    assert close_count == 1
    with connection_factory() as connection:
        durable_counts = (
            connection.execute("SELECT count(*) FROM evidence.items").fetchone(),
            connection.execute("SELECT count(*) FROM evidence.append_receipts").fetchone(),
        )
    assert durable_counts != empty_counts

    restarted_consumer = _AggregateConsumer(closing_delivery)
    restarted_process = compose_notion_aggregate_role_process(
        _aggregate_environment(),
        consumer=restarted_consumer,
        installation_loader=PostgresNotionAcquisitionInstallationLoader(connection_factory),
        capability=capability,
        shutdown_requested=lambda: bool(restarted_consumer.commits),
        idle_wait=lambda: None,
        readiness=lambda: True,
        close=close,
    )
    restarted_process.run()
    assert [receipt.outcome for receipt in restarted_consumer.commits] == [
        "EVIDENCE_STORED_PENDING_GROUNDING"
    ]
    assert close_count == 2
    with connection_factory() as connection:
        assert (
            connection.execute("SELECT count(*) FROM evidence.items").fetchone(),
            connection.execute("SELECT count(*) FROM evidence.append_receipts").fetchone(),
        ) == durable_counts

    first = capability.project_page(
        installation=installation,
        assertion=assertion,
        page_id="page-root",
    )
    replay = capability.project_page(
        installation=installation,
        assertion=assertion,
        page_id="page-root",
    )

    assert replay == first
    assert first.capture_inventory_digest
    assert first.document.section_count >= 1
    manifest = evidence.document_manifest(
        tenant, authority.source_instance_id, "notion:page:page-root", principal
    )
    assert manifest is not None
    assert manifest.revision_key == "2026-09-01T00:00:00.000000+00:00"
    first_lineage = evidence.current_document_lineage(
        tenant, authority.source_instance_id, "notion:page:page-root"
    )
    assert first_lineage is not None
    assert first_lineage.current_revision_key == "2026-09-01T00:00:00.000000+00:00"
    assert first_lineage.predecessor_revision_key is None
    assert (
        evidence.current_document_lineage(
            TenantId("tenant-other"),
            authority.source_instance_id,
            "notion:page:page-root",
        )
        is None
    )

    # A fresh same-generation V3 window has new delivery orders, raw IDs and diagnostic IDs,
    # but the exact provider revision/body must reuse canonical IDs through the same owner.
    capture(
        "page/page-root/depth/1/block/page-root",
        "blocks_page_1.json",
        "notion_block_children",
        index=9,
        cursor_after="blocks-next",
        complete=False,
    )
    capture(
        "page/page-root/depth/1/block/page-root",
        "blocks_page_2.json",
        "notion_block_children",
        index=10,
    )
    capture(
        "page/page-root/depth/2/block/block-child",
        "nested_blocks.json",
        "notion_block_children",
        index=11,
    )
    capture("page/page-root/metadata", "page.json", "notion_page_metadata", index=12)
    fresh = capability.project_page(
        installation=installation, assertion=assertion, page_id="page-root"
    )
    assert fresh.capture_inventory_digest != first.capture_inventory_digest
    assert {item.evidence_id for item in fresh.document.inserted_evidence} == {
        item.evidence_id for item in first.document.inserted_evidence
    }
    assert all(
        evidence.get(tenant, item.evidence_id, principal) is not None
        for item in fresh.document.inserted_evidence
    )
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM evidence.document_revisions"
        ).fetchone() == (1,)

    changed_metadata = json.loads((FIXTURES / "page.json").read_bytes())
    changed_metadata["last_edited_time"] = "2026-11-04T00:00:00.000Z"
    changed_raw = json.dumps(changed_metadata, sort_keys=True, separators=(",", ":")).encode()
    capture(
        "page/page-root/metadata",
        None,
        "notion_page_metadata",
        index=13,
        raw_override=changed_raw,
    )
    capture(
        "page/page-root/depth/1/block/page-root",
        "blocks_page_1.json",
        "notion_block_children",
        index=14,
        cursor_after="blocks-next",
        complete=False,
    )
    capture(
        "page/page-root/depth/1/block/page-root",
        "blocks_page_2.json",
        "notion_block_children",
        index=15,
    )
    capture(
        "page/page-root/depth/2/block/block-child",
        "nested_blocks.json",
        "notion_block_children",
        index=16,
    )
    capture(
        "page/page-root/metadata",
        None,
        "notion_page_metadata",
        index=17,
        raw_override=changed_raw,
    )
    changed_entitlement = entitlement.model_copy(
        update={
            "source_acl_version": "notion-page-root-acl-v2",
            "observed_at": datetime(2026, 11, 5, tzinfo=UTC),
        }
    )

    updated = service.project_latest(
        installation=installation,
        authority=authority,
        page_id="page-root",
        entitlement=changed_entitlement,
        principal=principal,
    )
    updated_replay = service.project_latest(
        installation=installation,
        authority=authority,
        page_id="page-root",
        entitlement=changed_entitlement,
        principal=principal,
    )

    assert updated_replay == updated
    updated_manifest = evidence.document_manifest(
        tenant, authority.source_instance_id, "notion:page:page-root", principal
    )
    assert updated_manifest is not None
    assert updated_manifest.revision_key == "2026-11-04T00:00:00.000000+00:00"
    updated_lineage = evidence.current_document_lineage(
        tenant, authority.source_instance_id, "notion:page:page-root"
    )
    assert updated_lineage is not None
    assert updated_lineage.current_revision_key == "2026-11-04T00:00:00.000000+00:00"
    assert updated_lineage.predecessor_revision_key == "2026-09-01T00:00:00.000000+00:00"
