"""Actual bounded Notion resource observations preserve peer documents and reversible access."""

from __future__ import annotations

from datetime import timedelta

import pytest
from psycopg.conninfo import make_conninfo
from pydantic import SecretStr

from fyralis.app.ingestion_runtime import PostgresConnectionFactoryV1
from fyralis.app.notion_aggregate_composition import build_persisted_notion_aggregate_capability
from fyralis.app.notion_aggregate_worker import (
    NotionAggregateWorker,
    PostgresNotionAcquisitionInstallationLoader,
)
from fyralis.app.notion_coverage_state import PostgresNotionCoverageStoreV1
from fyralis.app.notion_ingestion_service_authorization import (
    NotionIngestionServiceAuthorizationIssuerV1,
)
from fyralis.app.notion_installation_authority import PostgresNotionInstallationAuthorityStore
from fyralis.app.notion_single_operator_authorization import (
    PostgresNotionSingleOperatorAuthorizationStore,
)
from fyralis.app.source_activation_notion import NotionActivationBindingProviderV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.notion.managed_replay import (
    prepare_managed_notion_data_source_capture_from_v3_v2,
    prepare_managed_notion_row_observation_from_v3_v1,
)
from fyralis.connectors.notion.managed_types import (
    ManagedNotionInstallationConfigV2,
    managed_notion_authority_v2,
)
from fyralis.connectors.notion.replay import load_notion_v3_capture_receipts
from fyralis.connectors.notion.row_attachments import (
    build_notion_data_source_attachment_inventory_v1,
)
from fyralis.connectors.notion.types import (
    NotionTrialLimitsV1,
    NotionTrustedDataSourceV1,
    NotionTrustedPageV1,
)
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawDeliveryV1,
    deserialize_raw_capture_message,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import AccessLabel, FrozenClock, TenantId
from fyralis.ingestion import AuthorityAssertionV1
from tests.app.test_notion_aggregate_fences_postgres import Queue
from tests.app.test_notion_managed_resources_postgres import NOW
from tests.app.test_notion_visibility_lifecycle_postgres import lifecycle_provider
from tests.deployment.test_database_access_postgres import _disposable_database


def test_rich2_hosted_row_file_bytes_reach_native_current_document():
    with _disposable_database() as (database, roles, passwords):
        tenant = TenantId("tenant-notion-lifecycle")

        def factory(role):
            return PostgresConnectionFactoryV1(
                lambda: make_conninfo(database, user=roles[role], password=passwords[role]),
                10,
                tenant_id=tenant,
            )

        source, aggregate, _route = (
            factory("source-runtime"),
            factory("notion-aggregate"),
            factory("document-projection"),
        )
        store = PostgresSourceConnectionStoreV1(source, tenant_id=tenant)
        connector, instance = "notion-lifecycle", "notion:lifecycle"
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        clock = FrozenClock(NOW + timedelta(hours=4))
        moment = [NOW]
        artifact = ManagedNotionInstallationConfigV2(
            tenant_id=tenant,
            source_instance_id=instance,
            connector_installation_id=connector,
            installation_generation=1,
            enabled=True,
            base_url="https://api.notion.com",
            expected_workspace_identity="workspace-synthetic",
            authorized_bot_id="bot-synthetic",
            credential_reference=EnvironmentSecretReferenceV1(variable_name="NOTION_TOKEN"),
            selected_pages=(
                NotionTrustedPageV1(
                    page_id="peer", display_name="Peer", access=AccessLabel(tenant_id=tenant)
                ),
            ),
            selected_data_sources=(
                NotionTrustedDataSourceV1(
                    data_source_id="table-alpha",
                    display_name="Tasks",
                    access=AccessLabel(tenant_id=tenant),
                ),
            ),
            http_limits=SourceHttpLimitsV1(),
            limits=NotionTrialLimitsV1(page_size=2, max_pages=10),
        )
        lc = SourceConnectionLifecycleV1(
            connector_installation_id=connector,
            installation_generation=1,
            canary_item_limit=10,
            commit_transition=store.commit_transition,
        )
        lc.record_authorization_ready(
            installation_generation=1,
            secret_reference=SourceSecretReferenceV1(secret_id="secret://synthetic/notion/token"),
        )
        lc.record_authority_verified(
            installation_generation=1, authority_reference="workspace-synthetic"
        )
        lc.record_scope_selected(installation_generation=1, scope_ids=artifact.scope_ids)
        lc.record_bounded_canary_passed(installation_generation=1, item_count=2)
        lc.record_ready(installation_generation=1)
        lc.activate(installation_generation=1)
        loader = PostgresNotionAcquisitionInstallationLoader(aggregate, expected_tenant_id=tenant)
        coverage_store = PostgresNotionCoverageStoreV1(aggregate, tenant_id=tenant)
        recorded = []

        def record(*args):
            recorded.append(args)
            coverage_store.record(*args)

        capability = build_persisted_notion_aggregate_capability(
            aggregate, objects=objects, clock=clock, record_coverage=record
        )

        outcomes = []
        row_observations = []

        def trigger(delivery):
            queue = Queue([delivery])
            result = NotionAggregateWorker(
                queue,
                loader,
                capability,
                expected_tenant_id=tenant,
                validate_fenced_delivery=loader.validate_fenced_delivery,
                visibility_observer=capability.visibility_observer,
            ).process_one()
            assert len(queue.commits) == 1
            outcomes.append(result)
            message = deserialize_raw_capture_message(delivery.message)
            if (
                message.resource_id == "data_source/table-alpha/page/row-one/metadata"
                and result.projection_count
                and not row_observations
            ):
                assert result.status.value == "projected"
                assertion = AuthorityAssertionV1(
                    tenant_id=tenant,
                    source_instance_id=instance,
                    connector_installation_id=connector,
                    installation_generation=1,
                    source_type="notion",
                )
                attempts = capability.data_sources.acquisition.completed_current_member_attempts(
                    loader(assertion),
                    cycle_resource_id="data_source/table-alpha/query",
                    schema_resource_id="data_source/table-alpha/schema",
                    member_resource_prefix="data_source/table-alpha/page/row-one/",
                    closing_resource_id=message.resource_id,
                    closing_capture_id=message.capture_id,
                )
                actual = load_notion_v3_capture_receipts(
                    tuple(attempt.receipt for attempt in attempts), objects=objects
                )
                point = prepare_managed_notion_row_observation_from_v3_v1(
                    actual,
                    authority=managed_notion_authority_v2(artifact),
                    data_source_id="table-alpha",
                    row_id="row-one",
                )
                assert len(point.row_capture("row-one").attachment_inventory.entries) == 2
                attachment_frames = [
                    value
                    for value in actual
                    if deserialize_raw_capture_message(value[0].message).resource_kind
                    == "notion_data_source_block_attachment"
                ]
                assert len(attachment_frames) == 2
                with pytest.raises(ValueError, match="incomplete"):
                    prepare_managed_notion_row_observation_from_v3_v1(
                        tuple(value for value in actual if value is not attachment_frames[0]),
                        authority=managed_notion_authority_v2(artifact),
                        data_source_id="table-alpha",
                        row_id="row-one",
                    )
                row_observations.append(point)
            return result

        def file_block(block_id, name):
            return {
                "object": "block",
                "id": block_id,
                "type": "file",
                "has_children": False,
                "file": {
                    "type": "file",
                    "name": name,
                    "file": {
                        "url": origin
                        + "/downloads/content/"
                        + block_id
                        + "?temporary="
                        + str(len(state["requests"]))
                    },
                    "caption": [],
                },
            }

        def transform(path, body):
            if path.startswith("/v1/blocks/row-") and path.endswith("/children"):
                row = path.split("/")[3]
                body["results"] = [
                    file_block("text-" + row, "notes.txt"),
                    file_block("binary-" + row, "archive.bin"),
                ]
            elif path.startswith("/v1/blocks/text-") or path.startswith("/v1/blocks/binary-"):
                block = path.split("/")[3]
                body = file_block(
                    block, "notes.txt" if block.startswith("text-") else "archive.bin"
                )
            elif path.startswith("/downloads/content/text-"):
                return "Bounded original UTF-8 attachment café".encode()
            elif path.startswith("/downloads/content/binary-"):
                return b"\x00\xffbounded-binary"
            return body

        with lifecycle_provider(transform) as (origin, state):

            def provider():
                return NotionActivationBindingProviderV1(
                    state=PostgresAcquisitionState(source),
                    authorities=PostgresNotionInstallationAuthorityStore(source),
                    record_ingestion_authorization=NotionIngestionServiceAuthorizationIssuerV1(
                        source
                    ).issue,
                    load_enabled=lambda: artifact,
                    load_lifecycle=lambda _: store.load(
                        connector_installation_id=connector, installation_generation=1
                    ),
                    resolve_credential=lambda: SourceRuntimeCredentialV1(
                        secret=SecretStr("synthetic")
                    ),
                    credential_reference="secret://synthetic/notion/token",
                    objects=objects,
                    broker=broker,
                    owner_id="lifecycle-native",
                    now=lambda: moment[0],
                    provider_free_base_url=origin,
                )

            runner = provider()()[0].runner
            pending_faults = ["capture_prepared", "custody_recorded"]
            resumed_faults = []

            def fail_status_stage(stage):
                if pending_faults and stage == pending_faults[0] and state["last_status"] == 404:
                    raise RuntimeError("synthetic status observation crash")

            def capture(minute):
                nonlocal runner
                moment[0] = NOW + timedelta(minutes=minute)
                runner.worker.after_stage = fail_status_stage
                first = len(broker.messages)
                for phase in (minute, minute + 5):
                    for tick in range(40):
                        instant = NOW + timedelta(minutes=phase, seconds=tick)
                        try:
                            result = runner.worker.process_one(now=instant)
                        except RuntimeError as error:
                            if str(error) != "synthetic status observation crash":
                                raise
                            failed_stage = pending_faults.pop(0)
                            before_requests = len(state["requests"])
                            runner = provider()()[0].runner
                            result = runner.worker.process_one(
                                now=instant + timedelta(microseconds=1)
                            )
                            assert result is not None
                            assert (
                                result.receipt.resource_kind == "notion_resource_access_observation"
                            )
                            assert len(state["requests"]) == before_requests
                            resumed_faults.append(failed_stage)
                            runner.worker.after_stage = fail_status_stage
                        if result is None:
                            # A regular poll can precede a microsecond-offset due time.
                            continue
                frames = tuple(
                    RawDeliveryV1(
                        stream_name="fyralis.v1.raw.notion",
                        partition=0,
                        offset=offset,
                        message=broker.messages[offset],
                    )
                    for offset in range(first, len(broker.messages))
                )
                for frame in frames:
                    trigger(frame)
                return frames

            initial = capture(2)
            lc.record_initial_sync_healthy(installation_generation=1)
            authority = managed_notion_authority_v2(artifact)
            principal, _ = PostgresNotionSingleOperatorAuthorizationStore(
                aggregate
            ).load_data_source(authority, "table-alpha")
            ledger = EvidenceLedger(aggregate, clock=clock)
            key = "notion:data_source:table-alpha:page:row-one"
            manifest = ledger.document_manifest(tenant, instance, key, principal)
            assert manifest is not None
            records = [
                ledger.get(tenant, section.evidence_id, principal) for section in manifest.sections
            ]
            text = "\n".join(record.candidate.content for record in records)
            assert len(row_observations) == 1
            assert "Bounded original UTF-8 attachment café" in text
            assert "archive.bin" in text and "Binary file reference" in text
            installation = runner.worker.installation
            attempts = PostgresAcquisitionState(
                aggregate
            ).completed_attempts_before_latest_cycle_start(
                installation,
                resource_id_prefix="data_source/table-alpha/",
                cycle_resource_id="data_source/table-alpha/query",
            )
            prepared = prepare_managed_notion_data_source_capture_from_v3_v2(
                load_notion_v3_capture_receipts(
                    tuple(attempt.receipt for attempt in attempts), objects=objects
                ),
                authority=authority,
                data_source_id="table-alpha",
            )
            row = prepared.row_capture("row-one")
            assert row.attachment_inventory is not None
            assert len(row.attachment_inventory.entries) == 2
            with pytest.raises(ValueError, match="incomplete"):
                build_notion_data_source_attachment_inventory_v1(
                    row.inventory, row.block_pages, row.attachment_pages[:-1]
                )
            wrong = row.attachment_pages[0].model_copy(
                update={
                    "resource_id": row.attachment_pages[0].resource_id.replace(
                        "/row-one/", "/foreign-row/"
                    )
                }
            )
            with pytest.raises(ValueError, match="outside"):
                build_notion_data_source_attachment_inventory_v1(
                    row.inventory, row.block_pages, (wrong, *row.attachment_pages[1:])
                )
            corrupt = row.attachment_pages[0].model_copy(update={"raw_response": b"corrupt"})
            with pytest.raises(ValueError, match="custody"):
                build_notion_data_source_attachment_inventory_v1(
                    row.inventory, row.block_pages, (corrupt, *row.attachment_pages[1:])
                )
            first_key, first_ids = (
                manifest.revision_key,
                tuple(section.evidence_id for section in manifest.sections),
            )
            fresh = capture(12)
            capability = build_persisted_notion_aggregate_capability(
                aggregate, objects=objects, clock=clock
            )
            for frame in (*initial, *fresh):
                trigger(frame)
            restarted = ledger.document_manifest(tenant, instance, key, principal)
            assert (
                restarted.revision_key == first_key
                and tuple(section.evidence_id for section in restarted.sections) == first_ids
            )
            from fyralis.workflows import DocumentRouteCoordinator

            outbox = EvidenceLedger(_route, clock=clock)
            assert DocumentRouteCoordinator(outbox, clock=clock).run_once(
                tenant, "row-file-native", source_instance_id=instance
            )
            with _route() as connection:
                pending = {
                    result[0]
                    for result in connection.execute(
                        "SELECT evidence_id FROM evidence.route_outbox WHERE tenant_id=%s",
                        (tenant,),
                    ).fetchall()
                }
            assert set(first_ids) <= pending
            assert "temporary=" not in text
