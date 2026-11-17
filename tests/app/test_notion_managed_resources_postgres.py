"""Managed mixed Notion resources through actual native nonowner acquisition and document owners."""

from __future__ import annotations

import json
import threading
from contextlib import contextmanager
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import pytest
from psycopg.conninfo import make_conninfo
from pydantic import SecretStr

from fyralis.app.ingestion_runtime import PostgresConnectionFactoryV1
from fyralis.app.notion_aggregate_composition import build_persisted_notion_aggregate_capability
from fyralis.app.notion_aggregate_worker import (
    NotionAggregateWorker,
    PostgresNotionAcquisitionInstallationLoader,
)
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
    NotionInstallationConfigV1,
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
from fyralis.foundation import AccessLabel, EvidenceId, FrozenClock, TenantId
from fyralis.ingestion import AuthorityAssertionV1
from fyralis.workflows import DocumentRouteCoordinator
from tests.app.test_notion_managed_g0_postgres import NOW
from tests.app.test_notion_v3_data_source_ingestion import _row
from tests.app.test_notion_v3_page_ingestion import _AggregateConsumer
from tests.deployment.test_database_access_postgres import _disposable_database


def _page(page_id, ds=None):
    payload = _row(edited_at=(NOW + timedelta(minutes=1)).isoformat(), title="Reviewed work")
    payload["id"] = page_id
    payload["parent"] = (
        {"type": "workspace", "workspace": True}
        if ds is None
        else {"type": "data_source_id", "data_source_id": ds}
    )
    return payload


@contextmanager
def provider_http():
    requests = []
    include_future_row = [False]
    rows = {"table-alpha": "row-alpha", "table-beta": "row-beta"}

    class Handler(BaseHTTPRequestHandler):
        def respond(self):
            path = urlsplit(self.path).path
            requests.append((path, self.headers.get("Authorization")))
            if path == "/v1/users/me":
                body = {
                    "object": "user",
                    "id": "bot-synthetic",
                    "type": "bot",
                    "bot": {"workspace_id": "workspace-synthetic"},
                }
            elif path.startswith("/v1/data_sources/"):
                ds = path.split("/")[3]
                if path.endswith("/query"):
                    query_rows = [_page(rows[ds], ds)]
                    if include_future_row[0] and ds == "table-alpha":
                        query_rows.append(_page("row-alpha-new", ds))
                    body = {
                        "object": "list",
                        "has_more": False,
                        "next_cursor": None,
                        "results": query_rows,
                    }
                else:
                    body = {
                        "object": "data_source",
                        "id": ds,
                        "properties": {"Name": {"id": "title", "type": "title", "title": {}}},
                    }
            elif "/properties/" in path:
                body = {
                    "object": "list",
                    "has_more": False,
                    "next_cursor": None,
                    "results": [
                        {
                            "object": "property_item",
                            "id": "title",
                            "type": "title",
                            "title": {"plain_text": "Reviewed work"},
                        }
                    ],
                    "property_item": {
                        "id": "title",
                        "type": "title",
                        "title": {},
                        "next_url": None,
                    },
                }
            elif path.startswith("/v1/pages/"):
                page_id = path.split("/")[3]
                ds = next((key for key, value in rows.items() if value == page_id), None)
                if page_id == "row-alpha-new":
                    ds = "table-alpha"
                body = _page(page_id, ds)
            elif path.startswith("/v1/blocks/"):
                body = {
                    "object": "list",
                    "has_more": False,
                    "next_cursor": None,
                    "results": [
                        {
                            "object": "block",
                            "id": "block-" + path.split("/")[3],
                            "type": "paragraph",
                            "has_children": False,
                            "paragraph": {
                                "rich_text": [
                                    {
                                        "type": "text",
                                        "plain_text": "Bounded reviewed body",
                                        "text": {"content": "Bounded reviewed body"},
                                    }
                                ]
                            },
                        }
                    ],
                }
            else:
                raise AssertionError(path)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        do_GET = respond
        do_POST = respond

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", requests, include_future_row
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_managed_mixed_resources_and_legacy_page_to_row_native_correction(tmp_path):
    with _disposable_database() as (database, roles, passwords):
        tenant = TenantId("tenant-notion-g4")

        def factory(role):
            return PostgresConnectionFactoryV1(
                lambda: make_conninfo(database, user=roles[role], password=passwords[role]),
                10,
                tenant_id=tenant,
            )

        source, aggregate, route = (
            factory("source-runtime"),
            factory("notion-aggregate"),
            factory("document-projection"),
        )
        store = PostgresSourceConnectionStoreV1(source, tenant_id=tenant)
        connector, instance = "notion-g4", "notion:g4"
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        clock = FrozenClock(NOW + timedelta(hours=1))
        moment = [NOW]

        def approve(config, predecessor=None):
            lc = (
                SourceConnectionLifecycleV1(
                    connector_installation_id=connector,
                    installation_generation=config.installation_generation,
                    canary_item_limit=10,
                    commit_transition=store.commit_transition,
                )
                if predecessor is None
                else store.start_successor(
                    connector_installation_id=connector, predecessor_generation=predecessor
                )
            )
            gen = config.installation_generation
            lc.record_authorization_ready(
                installation_generation=gen,
                secret_reference=SourceSecretReferenceV1(
                    secret_id="secret://synthetic/notion/token"
                ),
            )
            lc.record_authority_verified(
                installation_generation=gen, authority_reference="workspace-synthetic"
            )
            scopes = (
                config.scope_ids
                if isinstance(config, ManagedNotionInstallationConfigV2)
                else tuple(config.allowed_page_ids)
            )
            lc.record_scope_selected(installation_generation=gen, scope_ids=scopes)
            lc.record_bounded_canary_passed(installation_generation=gen, item_count=1)
            lc.record_ready(installation_generation=gen)
            lc.activate(installation_generation=gen)
            return lc

        def config(gen, *, legacy=False):
            common = dict(
                tenant_id=tenant,
                source_instance_id=instance,
                connector_installation_id=connector,
                installation_generation=gen,
                enabled=True,
                base_url="https://api.notion.com",
                expected_workspace_identity="workspace-synthetic",
                authorized_bot_id="bot-synthetic",
                credential_reference=EnvironmentSecretReferenceV1(variable_name="NOTION_TOKEN"),
                http_limits=SourceHttpLimitsV1(),
                limits=NotionTrialLimitsV1(page_size=2, max_pages=10),
            )
            if legacy:
                return NotionInstallationConfigV1(
                    **common,
                    allowed_page_ids=frozenset({"row-alpha"}),
                    selected_pages=(
                        NotionTrustedPageV1(
                            page_id="row-alpha",
                            display_name="Task",
                            access=AccessLabel(tenant_id=tenant),
                        ),
                    ),
                    notion_version="2022-06-28",
                )
            return ManagedNotionInstallationConfigV2(
                **common,
                selected_pages=(
                    NotionTrustedPageV1(
                        page_id="standalone",
                        display_name="Standalone",
                        access=AccessLabel(tenant_id=tenant),
                    ),
                ),
                selected_data_sources=tuple(
                    NotionTrustedDataSourceV1(
                        data_source_id=ds,
                        display_name=ds,
                        access=AccessLabel(
                            tenant_id=tenant, required_compartments=frozenset({"team:reviewed"})
                        ),
                    )
                    for ds in ("table-alpha", "table-beta")
                ),
            )

        def provider(config, origin, issuer=True):
            return NotionActivationBindingProviderV1(
                state=PostgresAcquisitionState(source),
                authorities=PostgresNotionInstallationAuthorityStore(source),
                record_ingestion_authorization=NotionIngestionServiceAuthorizationIssuerV1(
                    source
                ).issue
                if issuer
                else None,
                load_enabled=lambda: config,
                load_lifecycle=lambda artifact: store.load(
                    connector_installation_id=connector,
                    installation_generation=artifact.installation_generation,
                ),
                resolve_credential=lambda: SourceRuntimeCredentialV1(
                    secret=SecretStr("synthetic-per-installation")
                ),
                credential_reference="secret://synthetic/notion/token",
                objects=objects,
                broker=broker,
                owner_id="g4-single-worker",
                now=lambda: moment[0],
                provider_free_base_url=origin,
            )

        def trigger(offset):
            worker = NotionAggregateWorker(
                _AggregateConsumer(
                    RawDeliveryV1(
                        stream_name="fyralis.v1.raw.notion",
                        partition=0,
                        offset=offset,
                        message=broker.messages[offset],
                    )
                ),
                PostgresNotionAcquisitionInstallationLoader(aggregate),
                build_persisted_notion_aggregate_capability(
                    aggregate, objects=objects, clock=clock
                ),
            )
            return worker.process_one()

        def capture(config, origin):
            binding = provider(config, origin)()[0]
            installation = binding.runner.installation
            assert installation.max_concurrent_leases == (
                2 if isinstance(config, NotionInstallationConfigV1) else 1
            )
            first = len(broker.messages)
            for delta in (timedelta(), timedelta(minutes=5)):
                for tick in range(25):
                    result = binding.runner.worker.process_one(
                        now=moment[0] + delta + timedelta(microseconds=tick)
                    )
                    if result is None:
                        break
            assert len(broker.messages) > first
            results = [trigger(offset) for offset in range(first, len(broker.messages))]
            return installation, results

        ledger = EvidenceLedger(aggregate, clock=clock)
        with provider_http() as (origin, requests, include_future_row):
            legacy = config(1, legacy=True)
            old_lc = approve(legacy)
            capture(legacy, origin)
            with aggregate() as connection:
                old_ids = tuple(
                    EvidenceId(row[0])
                    for row in connection.execute(
                        "SELECT evidence_id FROM evidence.items WHERE tenant_id=%s", (tenant,)
                    )
                )
            assert old_ids
            old_authority = PostgresNotionInstallationAuthorityStore(aggregate).load_pages(
                AuthorityAssertionV1(
                    tenant_id=tenant,
                    source_instance_id=instance,
                    connector_installation_id=connector,
                    installation_generation=1,
                    source_type="notion",
                )
            )
            _, old_principal = PostgresNotionSingleOperatorAuthorizationStore(aggregate).load_page(
                old_authority, "row-alpha"
            )
            assert all(ledger.get(tenant, key, old_principal) is not None for key in old_ids)
            old_lc.disconnect(installation_generation=1)
            managed = config(2)
            approve(managed, 1)
            moment[0] = NOW + timedelta(minutes=10)
            assert all(ledger.get(tenant, key, old_principal) is None for key in old_ids)
            before = len(requests)
            with pytest.raises(Exception, match="issuer is not configured"):
                provider(managed, origin, issuer=False)()
            assert len(requests) == before
            _installation, results = capture(managed, origin)
            assert any(result.projection_count for result in results)
            authority = PostgresNotionInstallationAuthorityStore(aggregate).load(
                AuthorityAssertionV1(
                    tenant_id=tenant,
                    source_instance_id=instance,
                    connector_installation_id=connector,
                    installation_generation=2,
                    source_type="notion",
                )
            )
            assert authority == managed_notion_authority_v2(managed)
            policy = PostgresNotionSingleOperatorAuthorizationStore(aggregate)
            _page_entitlement, page_principal = policy.load_page(authority, "standalone")
            row_principal, _row_entitlement = policy.load_data_source(authority, "table-alpha")
            assert row_principal.compartments == frozenset({"team:reviewed"})
            keys = (
                "notion:page:standalone",
                "notion:data_source:table-alpha:page:row-alpha",
                "notion:data_source:table-beta:page:row-beta",
            )
            for key in keys:
                principal = page_principal if key == keys[0] else row_principal
                manifest = ledger.document_manifest(tenant, instance, key, principal)
                assert manifest is not None and manifest.sections
                assert all(
                    ledger.get(tenant, section.evidence_id, principal) is not None
                    for section in manifest.sections
                )
            assert all(ledger.get(tenant, key, old_principal) is None for key in old_ids)
            cap = build_persisted_notion_aggregate_capability(
                aggregate, objects=objects, clock=clock
            )
            assertion = AuthorityAssertionV1(
                tenant_id=tenant,
                source_instance_id=instance,
                connector_installation_id=connector,
                installation_generation=2,
                source_type="notion",
            )
            with pytest.raises(ValueError, match="parent digest"):
                cap.project_page(
                    installation=_installation.model_copy(update={"authority_digest": "f" * 64}),
                    assertion=assertion,
                    page_id="standalone",
                )
            with pytest.raises(ValueError, match="outside current authority"):
                cap.project_data_source(
                    installation=_installation, assertion=assertion, data_source_id="foreign-table"
                )
            with pytest.raises(Exception, match=r"unavailable|registered|missing|not found"):
                cap.project_page(
                    installation=_installation.model_copy(update={"tenant_id": "foreign"}),
                    assertion=assertion.model_copy(update={"tenant_id": "foreign"}),
                    page_id="standalone",
                )
            # Exact same V3 custody replay/restart keeps immutable content and route identities.
            with aggregate() as connection:
                before_rows = connection.execute(
                    "SELECT document_key,current_revision_key FROM evidence.document_heads "
                    "WHERE tenant_id=%s ORDER BY document_key",
                    (tenant,),
                ).fetchall()
            trigger(len(broker.messages) - 1)
            with aggregate() as connection:
                assert (
                    connection.execute(
                        "SELECT document_key,current_revision_key FROM evidence.document_heads "
                        "WHERE tenant_id=%s ORDER BY document_key",
                        (tenant,),
                    ).fetchall()
                    == before_rows
                )
            outbox = EvidenceLedger(route, clock=clock)
            claimed = outbox.claim_document_outbox(
                tenant,
                "g4-document-owner",
                20,
                clock.now() + timedelta(minutes=1),
                source_instance_id=instance,
            )
            assert claimed
            current = store.load(connector_installation_id=connector, installation_generation=2)
            current.require_action(installation_generation=2)
            assert (
                outbox.claim_document_outbox(
                    tenant,
                    "paused",
                    20,
                    clock.now() + timedelta(minutes=1),
                    source_instance_id=instance,
                )
                == ()
            )
            for key in keys:
                assert (
                    ledger.document_manifest(
                        tenant, instance, key, row_principal if key != keys[0] else page_principal
                    )
                    is None
                )
            with pytest.raises(Exception, match="source authority changed"):
                outbox.acknowledge_document_outbox(tenant, claimed[0].event_id, "g4-document-owner")
            current.disconnect(installation_generation=2)
            mistaken = config(3).model_copy(
                update={
                    "selected_pages": (
                        NotionTrustedPageV1(
                            page_id="row-alpha",
                            display_name="Duplicate task",
                            access=AccessLabel(tenant_id=tenant),
                        ),
                    )
                }
            )
            mistaken_lc = approve(mistaken, 2)
            moment[0] = NOW + timedelta(minutes=20)
            count = len(broker.messages)
            with pytest.raises(Exception, match="Review a successor scope"):
                provider(mistaken, origin)()[0].runner.worker.process_one(now=moment[0])
            assert len(broker.messages) == count  # No overlapping query/child custody.
            mistaken_lc.disconnect(installation_generation=3)
            corrected = config(4).model_copy(update={"selected_pages": ()})
            # Explicit review removes the duplicate representation without a provider edit.
            approve(corrected, 3)
            moment[0] = NOW + timedelta(minutes=30)
            capture(corrected, origin)
            corrected_authority = PostgresNotionInstallationAuthorityStore(aggregate).load(
                assertion.model_copy(update={"installation_generation": 4})
            )
            corrected_principal, _ = policy.load_data_source(corrected_authority, "table-alpha")
            for key in keys[1:]:
                manifest = ledger.document_manifest(tenant, instance, key, corrected_principal)
                assert manifest is not None and manifest.sections
            assert ledger.document_manifest(tenant, instance, keys[0], page_principal) is None
            with aggregate() as connection:
                # Same row revisions reuse the original immutable content despite new grant custody.
                assert (
                    connection.execute(
                        "SELECT document_key,current_revision_key FROM evidence.document_heads "
                        "WHERE tenant_id=%s ORDER BY document_key",
                        (tenant,),
                    ).fetchall()
                    == before_rows
                )
            # A reviewed data source includes future rows, discovered at the unchanged cadence.
            include_future_row[0] = True
            moment[0] = NOW + timedelta(minutes=40)
            capture(corrected, origin)
            future_key = "notion:data_source:table-alpha:page:row-alpha-new"
            future_manifest = ledger.document_manifest(
                tenant, instance, future_key, corrected_principal
            )
            assert future_manifest is not None and future_manifest.sections
            assert all(
                ledger.get(tenant, section.evidence_id, corrected_principal) is not None
                for section in future_manifest.sections
            )
            assert (
                store.latest_generation(connector_installation_id=connector, minimum_generation=1)
                == 4
            )
            # The original failed-ack lease expires naturally before bounded recovery.
            recovered_clock = FrozenClock(NOW + timedelta(hours=2))
            recovered_outbox = EvidenceLedger(route, clock=recovered_clock)
            delivered = DocumentRouteCoordinator(recovered_outbox, clock=recovered_clock).run_once(
                tenant, "g4-current-document-owner", source_instance_id=instance
            )
            assert delivered
            with route() as connection:
                pending_ids = {
                    row[0]
                    for row in connection.execute(
                        "SELECT evidence_id FROM evidence.route_outbox WHERE tenant_id=%s",
                        (tenant,),
                    ).fetchall()
                }
                assert {section.evidence_id for section in future_manifest.sections} <= pending_ids
            assert (
                DocumentRouteCoordinator(recovered_outbox, clock=recovered_clock).run_once(
                    tenant, "g4-restarted-document-owner", source_instance_id=instance
                )
                == ()
            )
            assert all(auth == "Bearer synthetic-per-installation" for _, auth in requests)
