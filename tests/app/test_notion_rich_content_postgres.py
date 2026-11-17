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
from fyralis.connectors.notion.inventory import NotionCaptureWindowChanged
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
from fyralis.evidence import EvidenceLedger
from fyralis.evidence.errors import DocumentRevisionConflict
from fyralis.foundation import AccessLabel, FrozenClock, TenantId
from tests.app.test_notion_aggregate_fences_postgres import Queue
from tests.app.test_notion_managed_resources_postgres import NOW
from tests.app.test_notion_visibility_lifecycle_postgres import lifecycle_provider
from tests.deployment.test_database_access_postgres import _disposable_database


def test_rich1_provider_values_and_references_reach_native_current_document():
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

        computed = [16]
        computed_enabled = [False]
        rich_enabled = [False]
        provider_stamp = [None]
        equation = ["E=mc^2"]
        resolver = capability.data_sources.rich_revisions
        assert resolver is not None
        real_resolve = resolver.resolve
        snapshots = []

        def resolve(value, **kwargs):
            snapshots.append((value, kwargs))
            return real_resolve(value, **kwargs)

        resolver.resolve = resolve

        def transform(path, body):
            if not computed_enabled[0]:
                return body
            if path.endswith("/query") or (
                path.startswith("/v1/pages/row-") and "/properties/" not in path
            ):
                rows = body["results"] if path.endswith("/query") else [body]
                for row in rows:
                    if provider_stamp[0] is not None:
                        row["last_edited_time"] = provider_stamp[0].isoformat()
                    row["properties"].update(
                        {
                            "Computed": {
                                "id": "calc",
                                "type": "formula",
                                "formula": {"type": "number", "number": computed[0]},
                            },
                            "Related": {
                                "id": "rel",
                                "type": "relation",
                                "relation": [{"id": "reference-one"}],
                                "has_more": True,
                            },
                            "Total": {
                                "id": "roll",
                                "type": "rollup",
                                "rollup": {"type": "number", "number": 13, "function": "sum"},
                            },
                        }
                    )
                    if not rich_enabled[0]:
                        row["properties"].pop("Related")
                        row["properties"].pop("Total")
            elif path == "/v1/data_sources/table-alpha":
                body["properties"].update(
                    {
                        "Computed": {
                            "id": "calc",
                            "type": "formula",
                            "formula": {
                                "expression": 'prop("Related").map(current.prop("Score")).sum()'
                            },
                        },
                        "Related": {
                            "id": "rel",
                            "type": "relation",
                            "relation": {"data_source_id": "reference-table"},
                        },
                        "Total": {
                            "id": "roll",
                            "type": "rollup",
                            "rollup": {
                                "function": "sum",
                                "relation_property_id": "rel",
                                "rollup_property_id": "amount",
                            },
                        },
                    }
                )
                if not rich_enabled[0]:
                    body["properties"].pop("Related")
                    body["properties"].pop("Total")
                    body["properties"]["Computed"]["formula"]["expression"] = "16"
            elif path.endswith("/properties/rel") or path.endswith("/properties/roll"):
                rollup = path.endswith("/roll")
                second = bool(state["last_query"].get("start_cursor"))
                refs = ["reference-three"] if second else ["reference-one", "reference-two"]
                body = {
                    "object": "list",
                    "has_more": not second,
                    "next_cursor": None if second else "next-ref",
                    "results": [
                        {
                            "object": "property_item",
                            "id": "rel",
                            "type": "relation",
                            "relation": {"id": ref},
                        }
                        for ref in refs
                    ],
                    "property_item": {
                        "id": "roll" if rollup else "rel",
                        "type": "rollup" if rollup else "relation",
                        "next_url": None if second else origin + path + "?start_cursor=next-ref",
                    },
                }
                if rollup:
                    body["property_item"]["rollup"] = (
                        {"type": "number", "number": 13, "function": "sum"}
                        if second
                        else {"type": "incomplete", "incomplete": {}, "function": "sum"}
                    )
                else:
                    body["property_item"]["relation"] = {}
            elif (
                rich_enabled[0]
                and path.startswith("/v1/blocks/row-")
                and path.endswith("/children")
            ):
                row = path.split("/")[3]
                body["results"].extend(
                    [
                        {
                            "object": "block",
                            "id": "equation-" + row,
                            "type": "equation",
                            "has_children": False,
                            "equation": {"expression": equation[0]},
                        },
                        {
                            "object": "block",
                            "id": "bookmark-" + row,
                            "type": "bookmark",
                            "has_children": False,
                            "bookmark": {
                                "url": "https://company.invalid/design",
                                "caption": [{"plain_text": "Design reference"}],
                            },
                        },
                    ]
                )
                # Page-size remains2: native recursive capture must not exceed the reviewed limit.
                if state["last_query"].get("start_cursor"):
                    body["results"] = [
                        {
                            "object": "block",
                            "id": "image-" + row,
                            "type": "image",
                            "has_children": False,
                            "image": {
                                "type": "external",
                                "external": {"url": "https://assets.invalid/diagram.png"},
                                "caption": [{"plain_text": "Deployment diagram"}],
                            },
                        },
                        {
                            "object": "block",
                            "id": "pdf-" + row,
                            "type": "pdf",
                            "has_children": False,
                            "pdf": {
                                "type": "file",
                                "file": {
                                    "url": "https://prod-files-secure.s3.us-west-2.amazonaws.com/report.pdf?temporary-signature=synthetic"
                                },
                                "caption": [{"plain_text": "Original report"}],
                            },
                        },
                    ]
                else:
                    body["results"] = body["results"][1:]
                    body["has_more"] = True
                    body["next_cursor"] = "blocks-more"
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
            assert ordinary is not None and not ordinary.revision_key.startswith("notion-rich-v3:")
            capture(12)
            same = ledger.document_manifest(tenant, instance, key, principal)
            assert same.revision_key == ordinary.revision_key and same.sections == ordinary.sections
            computed_enabled[0] = True
            capture(22)
            upgraded = ledger.document_manifest(tenant, instance, key, principal)
            assert upgraded is not None and upgraded.revision_key.startswith("notion-rich-v3:")
            with aggregate() as connection:
                assert connection.execute(
                    "SELECT source_updated_at FROM evidence.document_revisions "
                    "WHERE tenant_id=%s AND source_instance_id=%s "
                    "AND document_key=%s AND revision_key=%s",
                    (tenant, instance, key, upgraded.revision_key),
                ).fetchone()[0] == NOW + timedelta(minutes=1)
            rich_enabled[0] = True
            provider_stamp[0] = NOW + timedelta(minutes=2)
            initial_frames = capture(32)
            initial_snapshot = next(
                (value, kwargs)
                for value, kwargs in reversed(snapshots)
                if value.primary_object_claim.reference_value == "row-one"
            )
            manifest = ledger.document_manifest(tenant, instance, key, principal)
            assert manifest is not None, (
                "ordinary approved rich row must publish rather than remain an exclusion"
            )
            records = [
                ledger.get(tenant, section.evidence_id, principal) for section in manifest.sections
            ]
            assert all(record is not None for record in records)
            text = "\n".join(record.candidate.content for record in records)
            assert '"number":16' in text and '"value":13' in text
            assert "reference-three" in text and "E=mc^2" in text
            assert "Deployment diagram" in text and "Original report" in text
            assert "temporary-signature" not in text
            with aggregate() as connection:
                attrs = dict(
                    connection.execute(
                        "SELECT attribute_key,attribute_value "
                        "FROM evidence.document_revision_attributes "
                        "WHERE tenant_id=%s AND source_instance_id=%s "
                        "AND document_key=%s AND revision_key=%s",
                        (tenant, instance, key, manifest.revision_key),
                    ).fetchall()
                )
            assert attrs["notion_media_text_extraction"] == "not_performed"
            assert attrs["notion_relation_representation"] == "reference_only"
            from fyralis.workflows import DocumentRouteCoordinator

            outbox = EvidenceLedger(_route, clock=clock)
            assert DocumentRouteCoordinator(outbox, clock=clock).run_once(
                tenant, "rich1", source_instance_id=instance
            )
            with _route() as connection:
                pending = {
                    row[0]
                    for row in connection.execute(
                        "SELECT evidence_id FROM evidence.route_outbox WHERE tenant_id=%s",
                        (tenant,),
                    ).fetchall()
                }
            assert {section.evidence_id for section in manifest.sections} <= pending
            assert not any("/pages/reference-" in path for path in state["requests"])
            # Provider-computed results can change without a parent page edit.
            computed[0] = 17
            capture(42)
            changed = ledger.document_manifest(tenant, instance, key, principal)
            assert changed is not None
            changed_text = "\n".join(
                ledger.get(tenant, section.evidence_id, principal).candidate.content
                for section in changed.sections
            )
            assert '"number":17' in changed_text
            changed_key = changed.revision_key
            capture(52)
            assert (
                ledger.document_manifest(tenant, instance, key, principal).revision_key
                == changed_key
            )
            computed[0] = 16
            capture(62)
            returned = ledger.document_manifest(tenant, instance, key, principal)
            assert returned.revision_key not in {manifest.revision_key, changed_key}
            for frame in initial_frames:
                trigger(frame)
            assert (
                ledger.document_manifest(tenant, instance, key, principal).revision_key
                == returned.revision_key
            )
            with pytest.raises(NotionCaptureWindowChanged):
                real_resolve(initial_snapshot[0], **initial_snapshot[1])
            provider_stamp[0] = NOW + timedelta(seconds=90)
            capture(72)
            assert (
                ledger.document_manifest(tenant, instance, key, principal).revision_key
                == returned.revision_key
            )
            provider_stamp[0] = NOW + timedelta(minutes=2)
            equation[0] = "Changed body at an unchanged provider stamp"
            computed[0] = 17
            with pytest.raises(DocumentRevisionConflict, match="nonobserved"):
                capture(82)
            equation[0] = "E=mc^2"
            capture(92)
            corrected = ledger.document_manifest(tenant, instance, key, principal)
            assert corrected.revision_key != returned.revision_key
