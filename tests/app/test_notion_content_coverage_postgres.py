"""Actual bounded Notion resource observations preserve peer documents and reversible access."""

from __future__ import annotations

from datetime import timedelta

import pytest
from psycopg.conninfo import make_conninfo
from psycopg.errors import InsufficientPrivilege
from pydantic import SecretStr

from fyralis.app.ingestion_runtime import PostgresConnectionFactoryV1
from fyralis.app.notion_aggregate_composition import build_persisted_notion_aggregate_capability
from fyralis.app.notion_aggregate_worker import (
    NotionAggregateWorker,
    PostgresNotionAcquisitionInstallationLoader,
)
from fyralis.app.notion_coverage_state import NotionCoverageConflict, PostgresNotionCoverageStoreV1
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
from fyralis.connectors.notion.coverage import NotionCoverageIssueV1, NotionUnsupportedCoverage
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
    deserialize_raw_capture_message,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import AccessLabel, FrozenClock, TenantId
from tests.app.test_notion_aggregate_fences_postgres import Queue
from tests.app.test_notion_managed_resources_postgres import NOW
from tests.app.test_notion_visibility_lifecycle_postgres import lifecycle_provider
from tests.deployment.test_database_access_postgres import _disposable_database


def test_native_known_unsupported_withdraws_only_resource_and_explicit_correction_restores():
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

        unsupported = [""]

        def transform(path, body):
            if unsupported[0] == "property" and (
                path.endswith("/query") or path == "/v1/pages/row-one"
            ):
                rows = body["results"] if path.endswith("/query") else [body]
                for row in rows:
                    if row["id"] == "row-one":
                        row["properties"]["Computed"] = {
                            "id": "calc",
                            "type": "formula",
                            "formula": {"type": "unsupported", "unsupported": {}},
                        }
            if unsupported[0] == "relation" and (
                path.endswith("/query") or path == "/v1/pages/row-one"
            ):
                rows = body["results"] if path.endswith("/query") else [body]
                for row in rows:
                    if row["id"] == "row-one":
                        row["properties"]["Related"] = {
                            "id": "rel",
                            "type": "rollup",
                            "rollup": {
                                "type": "unsupported",
                                "unsupported": {},
                                "function": "show_unique",
                            },
                        }
            if unsupported[0] == "relation" and path.endswith("/properties/rel"):
                body = {
                    "object": "list",
                    "has_more": False,
                    "next_cursor": None,
                    "results": [],
                    "property_item": {
                        "id": "rel",
                        "type": "rollup",
                        "rollup": {
                            "type": "unsupported",
                            "unsupported": {},
                            "function": "show_unique",
                        },
                        "next_url": None,
                    },
                }
            if unsupported[0] == "converted" and (
                path.endswith("/query") or path == "/v1/pages/row-one"
            ):
                rows = body["results"] if path.endswith("/query") else [body]
                for row in rows:
                    if row["id"] == "row-one":
                        row["properties"]["Related"] = {
                            "id": "rel",
                            "type": "rich_text",
                            "rich_text": [{"plain_text": "Reviewed text"}],
                        }
                        row["last_edited_time"] = (NOW + timedelta(minutes=140)).isoformat()
            if unsupported[0] == "converted" and path.endswith("/properties/rel"):
                body = {
                    "object": "list",
                    "has_more": False,
                    "next_cursor": None,
                    "results": [
                        {
                            "object": "property_item",
                            "id": "rel",
                            "type": "rich_text",
                            "rich_text": {"plain_text": "Reviewed text"},
                        }
                    ],
                    "property_item": {
                        "id": "rel",
                        "type": "rich_text",
                        "rich_text": {},
                        "next_url": None,
                    },
                }
            target = (
                "peer"
                if unsupported[0] in {"standalone", "external"}
                else "row-new"
                if unsupported[0] == "first"
                else "row-one"
            )
            if (
                unsupported[0] in {"block", "standalone", "attachment", "external", "first"}
                and path == f"/v1/blocks/{target}/children"
            ):
                body["results"][0] = {
                    "object": "block",
                    "id": "block-row-one",
                    "type": "unsupported",
                    "has_children": False,
                    "unsupported": {},
                }
                if unsupported[0] == "attachment":
                    body["results"][0] = {
                        "object": "block",
                        "id": "block-row-one",
                        "type": "file",
                        "has_children": False,
                        "file": {
                            "type": "external",
                            "name": "Report.txt",
                            "external": {
                                "url": "https://s3.us-west-2.amazonaws.com/secure.notion-static.com/synthetic.txt"
                            },
                        },
                    }
                if unsupported[0] == "external":
                    body["results"][0] = {
                        "object": "block",
                        "id": "block-peer",
                        "type": "file",
                        "has_children": False,
                        "file": {
                            "type": "external",
                            "name": "External.txt",
                            "external": {"url": "https://files.invalid/report.txt"},
                        },
                    }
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
            outbox = EvidenceLedger(_route, clock=clock)
            keys = (
                "notion:page:peer",
                "notion:data_source:table-alpha:page:row-one",
                "notion:data_source:table-alpha:page:row-two",
            )

            def visible(key):
                return ledger.document_manifest(tenant, instance, key, principal)

            assert all(visible(key) is not None for key in keys)
            unsupported[0] = "block"
            limited = capture(12)
            assert visible(keys[1]) is None
            installation = runner.worker.installation
            assert coverage_store.read_current(installation).limited_resource_count == 1
            assert (
                PostgresNotionCoverageStoreV1(aggregate, tenant_id=tenant)
                .read_current(installation)
                .limited_resource_count
                == 1
            )
            original = next(
                args
                for args in recorded
                if args[1] == "data_source/table-alpha/page/row-one" and not args[3]
            )
            coverage_store.record(*original)
            assert coverage_store.read_current(installation).limited_resource_count == 1
            current_issue = next(
                args
                for args in reversed(recorded)
                if args[1] == "data_source/table-alpha/page/row-one" and args[3]
            )
            conflicting = (
                NotionCoverageIssueV1.from_error(
                    current_issue[1], NotionUnsupportedCoverage("block", "template")
                ),
            )
            with pytest.raises(NotionCoverageConflict):
                coverage_store.record(*current_issue[:3], conflicting)
            assert (
                PostgresNotionCoverageStoreV1(source, tenant_id=tenant)
                .read_current(installation)
                .limited_resource_count
                == 1
            )
            with pytest.raises(InsufficientPrivilege):
                PostgresNotionCoverageStoreV1(source, tenant_id=tenant).record(*current_issue)
            with pytest.raises(InsufficientPrivilege), factory("grafana-runtime")() as connection:
                connection.execute(
                    "SELECT * FROM connector_runtime.notion_resource_coverage_current"
                )
            assert visible(keys[0]) is not None and visible(keys[2]) is not None
            unsupported[0] = ""
            capture(22)
            assert coverage_store.read_current(installation).limited_resource_count == 0
            assert all(visible(key) is not None for key in keys)
            for frame in limited:
                trigger(frame)
            assert all(visible(key) is not None for key in keys)
            from fyralis.app.notion_aggregate_worker import NotionAggregateDeliveryStatusV1

            assert any(outcome.coverage_issues for outcome in outcomes)
            for minute, mode in (
                (32, "property"),
                (52, "attachment"),
                (72, "standalone"),
                (92, "external"),
                (112, "relation"),
            ):
                outcomes.clear()
                unsupported[0] = mode
                limited = capture(minute)
                blocked_key = keys[0] if mode in {"standalone", "external"} else keys[1]
                assert visible(blocked_key) is None
                assert visible(keys[2]) is not None
                assert all(
                    event.document_key != blocked_key
                    for event in outbox.claim_document_outbox(
                        tenant,
                        f"coverage-{minute}",
                        10,
                        clock.now() + timedelta(minutes=1),
                        source_instance_id=instance,
                    )
                )
                issues = [issue for outcome in outcomes for issue in outcome.coverage_issues]
                assert issues and all(issue.remediation for issue in issues)
                assert coverage_store.read_current(installation).limited_resource_count >= 1
                assert any(
                    outcome.status is NotionAggregateDeliveryStatusV1.COVERAGE_LIMITED
                    for outcome in outcomes
                )
                unsupported[0] = ""
                capture(minute + 10)
                assert coverage_store.read_current(installation).limited_resource_count == 0
                assert all(visible(key) is not None for key in keys)
                for frame in limited:
                    trigger(frame)
                assert all(visible(key) is not None for key in keys)
            # The provider preserves property ID while converting its semantic type.
            # A real supported-content change has a newer provider revision; no conflict bypass.
            unsupported[0] = "relation"
            capture(132)
            assert visible(keys[1]) is None
            unsupported[0] = "converted"
            converted_frames = capture(142)
            assert all(visible(key) is not None for key in keys)
            converted_resources = [
                deserialize_raw_capture_message(frame.message).resource_id
                for frame in converted_frames
            ]
            assert any(resource.endswith("/item/rich_text/rel") for resource in converted_resources)
            assert not any(
                resource.endswith("/item/rollup/rel") for resource in converted_resources
            )
            assert coverage_store.read_current(installation).limited_resource_count == 0
            # A future table row can have an issue before any canonical document exists.
            state["rows"] = ["row-new", "row-two"]
            unsupported[0] = "first"
            outcomes.clear()
            fresh_frames = capture(152)
            new_key = "notion:data_source:table-alpha:page:row-new"
            assert visible(new_key) is None
            restart_store = PostgresNotionCoverageStoreV1(aggregate, tenant_id=tenant)
            current = restart_store.read_current(installation)
            assert current.limited_resource_count == 1, {
                "outcomes": [outcome.status.value for outcome in outcomes],
                "new_resource_kinds": [
                    deserialize_raw_capture_message(frame.message).resource_kind
                    for frame in fresh_frames
                    if "row-new" in deserialize_raw_capture_message(frame.message).resource_id
                ],
            }
            assert current.issues[0].resource_id == "data_source/table-alpha/page/row-new"
            unsupported[0] = ""
            capture(162)
            assert visible(new_key) is not None and visible(keys[2]) is not None
            assert restart_store.read_current(installation).limited_resource_count == 0
