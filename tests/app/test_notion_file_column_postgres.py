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
from fyralis.connectors.notion.managed_types import (
    ManagedNotionInstallationConfigV2,
    managed_notion_authority_v2,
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
)
from fyralis.evidence import DocumentOutboxClaimConflict, EvidenceLedger
from fyralis.foundation import AccessLabel, FrozenClock, TenantId
from tests.app.test_notion_aggregate_fences_postgres import Queue
from tests.app.test_notion_managed_resources_postgres import NOW
from tests.app.test_notion_visibility_lifecycle_postgres import lifecycle_provider
from tests.deployment.test_database_access_postgres import _disposable_database


def test_file_column_metadata_observations_preserve_scope_and_native_current_delivery():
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
            return result

        mode = ["absent"]
        names = ["report.pdf", "outside.txt", "upload.dat"]

        def transform(path, body):
            if mode[0] == "absent":
                return body
            if path.endswith("/query") or (
                path.startswith("/v1/pages/row-") and "/properties/" not in path
            ):
                rows = body["results"] if path.endswith("/query") else [body]
                for row in rows:
                    files = (
                        []
                        if mode[0] == "empty"
                        else [
                            {
                                "name": names[0],
                                "type": "file",
                                "file": {
                                    "url": "https://prod-files-secure.s3.us-west-2.amazonaws.com/private.pdf?token=hosted-"
                                    + str(len(state["requests"])),
                                    "expiry_time": (NOW + timedelta(hours=1)).isoformat(),
                                },
                            },
                            {
                                "name": names[1],
                                "type": "external",
                                "external": {
                                    "url": "https://external.invalid/report?token=external-secret"
                                },
                            },
                            {
                                "name": names[2],
                                "type": "file_upload",
                                "file_upload": {"id": "actual-upload-synthetic"},
                            },
                        ]
                    )
                    if mode[0] == "malformed":
                        files[1]["external"]["url"] = 123
                    row["properties"]["Files"] = {"id": "files-id", "type": "files", "files": files}
            elif path == "/v1/data_sources/table-alpha":
                body["properties"]["Files"] = {"id": "files-id", "type": "files", "files": {}}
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

            capture(2)
            lc.record_initial_sync_healthy(installation_generation=1)
            authority = managed_notion_authority_v2(artifact)
            principal, _ = PostgresNotionSingleOperatorAuthorizationStore(
                aggregate
            ).load_data_source(authority, "table-alpha")
            ledger = EvidenceLedger(aggregate, clock=clock)
            key = "notion:data_source:table-alpha:page:row-one"
            ordinary = ledger.document_manifest(tenant, instance, key, principal)
            assert ordinary is not None
            mode[0] = "empty"
            capture(12)
            empty = ledger.document_manifest(tenant, instance, key, principal)
            assert empty is not None, (
                "an ordinary empty file column must not withdraw the approved row"
            )
            assert empty.revision_key != ordinary.revision_key
            mode[0] = "full"
            capture(22)
            full = ledger.document_manifest(tenant, instance, key, principal)
            assert full is not None

            def text(manifest):
                return "\n".join(
                    ledger.get(tenant, section.evidence_id, principal).candidate.content
                    for section in manifest.sections
                )

            content = text(full)
            assert all(name in content for name in names)
            assert "notion.row_property_entry.observation" in content
            assert all(
                secret not in content
                for secret in ("external-secret", "token=", "prod-files-secure", "external.invalid")
            )
            capture(32)
            assert (
                ledger.document_manifest(tenant, instance, key, principal).revision_key
                == full.revision_key
            )
            names[0] = "renamed.pdf"
            capture(42)
            changed = ledger.document_manifest(tenant, instance, key, principal)
            assert changed.revision_key != full.revision_key and "renamed.pdf" in text(changed)
            mode[0] = "malformed"
            with pytest.raises(ValueError):
                capture(52)
            mode[0] = "full"
            capture(62)
            mode[0] = "absent"
            capture(72)
            removed = ledger.document_manifest(tenant, instance, key, principal)
            assert removed is not None and removed.revision_key != ordinary.revision_key
            assert "renamed.pdf" not in text(removed)
            assert not any(path.startswith("/downloads/") for path in state["requests"])
            from fyralis.workflows import DocumentRouteCoordinator

            outbox = EvidenceLedger(_route, clock=clock)
            provider_requests = tuple(state["requests"])
            with _route() as connection:
                current_ids = {
                    row[0]
                    for row in connection.execute(
                        """
                        SELECT DISTINCT section.evidence_id
                        FROM evidence.document_revision_sections AS section
                        JOIN evidence.document_heads AS head
                          ON head.tenant_id=section.tenant_id
                         AND head.source_instance_id=section.source_instance_id
                         AND head.document_key=section.document_key
                         AND head.current_revision_key=section.revision_key
                        WHERE head.tenant_id=%s AND head.source_instance_id=%s
                          AND head.is_active
                        """,
                        (tenant, instance),
                    ).fetchall()
                }
                all_member_ids = {
                    row[0]
                    for row in connection.execute(
                        """SELECT DISTINCT new_evidence_id
                           FROM evidence.document_route_members
                           WHERE tenant_id=%s AND new_evidence_id IS NOT NULL""",
                        (tenant,),
                    ).fetchall()
                }
            obsolete_ids = all_member_ids - current_ids
            assert obsolete_ids
            claimed = outbox.claim_document_outbox(
                tenant,
                "interrupted-owner",
                10,
                clock.now() + timedelta(seconds=5),
                source_instance_id=instance,
            )
            mixed = next(
                event
                for event in claimed
                if {member.new_evidence_id for member in event.members} & current_ids
                and {member.new_evidence_id for member in event.members} & obsolete_ids
            )
            with pytest.raises(DocumentOutboxClaimConflict):
                outbox.acknowledge_document_outbox(tenant, mixed.event_id, "wrong-owner")
            lc.pause(installation_generation=1)
            with pytest.raises(DocumentOutboxClaimConflict):
                outbox.acknowledge_document_outbox(tenant, mixed.event_id, "interrupted-owner")
            with _route() as connection:
                assert (
                    connection.execute(
                        "SELECT count(*) FROM evidence.route_outbox WHERE tenant_id=%s", (tenant,)
                    ).fetchone()[0]
                    == 0
                )
            lc.resume_to_ready(installation_generation=1)
            lc.activate(installation_generation=1)
            restarted_clock = FrozenClock(clock.now() + timedelta(seconds=10))
            restarted_outbox = EvidenceLedger(_route, clock=restarted_clock)
            coordinator = DocumentRouteCoordinator(restarted_outbox, clock=restarted_clock)
            for _ in range(20):
                if not coordinator.run_once(tenant, "file-column", source_instance_id=instance):
                    break
            else:
                pytest.fail("bounded fixture document handoff did not drain")
            with _route() as connection:
                pending = {
                    row[0]
                    for row in connection.execute(
                        "SELECT evidence_id FROM evidence.route_outbox WHERE tenant_id=%s",
                        (tenant,),
                    ).fetchall()
                }
            assert current_ids <= pending
            assert not obsolete_ids & pending
            assert {section.evidence_id for section in removed.sections} <= pending
            assert not coordinator.run_once(tenant, "replay", source_instance_id=instance)
            with _route() as connection:
                assert connection.execute(
                    "SELECT count(*) FROM evidence.route_outbox WHERE tenant_id=%s", (tenant,)
                ).fetchone()[0] == len(pending)
            assert tuple(state["requests"]) == provider_requests
