"""Actual bounded Notion resource observations preserve peer documents and reversible access."""

from __future__ import annotations

import json
import threading
from contextlib import contextmanager
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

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
    NotionTrialLimitsV1,
    NotionTrustedDataSourceV1,
    NotionTrustedPageV1,
)
from fyralis.connectors.notion.visibility import NotionAccessObservationV1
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
from tests.app.test_notion_managed_resources_postgres import NOW, _page
from tests.deployment.test_database_access_postgres import _disposable_database


@contextmanager
def lifecycle_provider(transform=None):
    state = {
        "denied": {},
        "rows": ["row-one", "row-two"],
        "requests": [],
        "last_status": 200,
        "moved": {},
    }

    class Handler(BaseHTTPRequestHandler):
        def respond(self):
            self.rfile.read(int(self.headers.get("Content-Length", "0")))
            path = urlsplit(self.path).path
            state["requests"].append(path)
            state["last_query"] = parse_qs(urlsplit(self.path).query)
            status = state["denied"].get(path, 200)
            state["last_status"] = status
            if status != 200:
                body = {"object": "error", "private": "not retained as provider body"}
            elif path == "/v1/users/me":
                body = {
                    "object": "user",
                    "id": "bot-synthetic",
                    "type": "bot",
                    "bot": {"workspace_id": "workspace-synthetic"},
                }
            elif path.endswith("/query"):
                body = {
                    "object": "list",
                    "has_more": False,
                    "next_cursor": None,
                    "results": [_page(row, "table-alpha") for row in state["rows"]],
                }
            elif path.startswith("/v1/data_sources/"):
                body = {
                    "object": "data_source",
                    "id": "table-alpha",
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
                body = _page(page_id, "table-alpha" if page_id.startswith("row-") else None)
                if page_id in state["moved"]:
                    body["parent"] = {
                        "type": "data_source_id",
                        "data_source_id": state["moved"][page_id],
                    }
            else:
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
                                        "plain_text": "Current bounded body",
                                        "text": {"content": "Current bounded body"},
                                    }
                                ]
                            },
                        }
                    ],
                }
            if transform is not None and status == 200:
                body = transform(path, body)
            payload = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        do_GET = respond
        do_POST = respond

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_native_resource_unknown_mixed_rows_complete_absence_and_explicit_restore():
    with _disposable_database() as (database, roles, passwords):
        tenant = TenantId("tenant-notion-lifecycle")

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
        connector, instance = "notion-lifecycle", "notion:lifecycle"
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        clock = FrozenClock(NOW + timedelta(hours=2))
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
        capability = build_persisted_notion_aggregate_capability(
            aggregate, objects=objects, clock=clock
        )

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
            return result

        with lifecycle_provider() as (origin, state):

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
                        instant = NOW + timedelta(minutes=phase, microseconds=tick)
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
                            break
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

            baseline = capture(2)
            lc.record_initial_sync_healthy(installation_generation=1)
            authority = managed_notion_authority_v2(artifact)
            policy = PostgresNotionSingleOperatorAuthorizationStore(aggregate)
            principal, _ = policy.load_data_source(authority, "table-alpha")
            ledger = EvidenceLedger(aggregate, clock=clock)
            outbox = EvidenceLedger(route, clock=clock)
            keys = (
                "notion:page:peer",
                "notion:data_source:table-alpha:page:row-one",
                "notion:data_source:table-alpha:page:row-two",
            )

            def visible(key):
                return ledger.document_manifest(tenant, instance, key, principal)

            before = {
                key: tuple(section.evidence_id for section in visible(key).sections) for key in keys
            }
            state["denied"]["/v1/pages/row-one"] = 404
            unknown = capture(12)
            assert (
                visible(keys[1]) is None
                and visible(keys[0]) is not None
                and visible(keys[2]) is not None
            )
            facts = [
                deserialize_raw_capture_message(frame.message)
                for frame in unknown
                if deserialize_raw_capture_message(frame.message).resource_kind
                == "notion_resource_access_observation"
            ]
            assert len(facts) == 2
            assert resumed_faults == ["capture_prepared", "custody_recorded"]
            for message in facts:
                fact = NotionAccessObservationV1.model_validate_json(
                    objects.read(message.object_key), strict=True
                )
                assert fact.status_code == 404 and fact.attestation_kind == "source_http_status"
            assert all(
                event.document_key != keys[1]
                for event in outbox.claim_document_outbox(
                    tenant,
                    "unknown-row",
                    10,
                    clock.now() + timedelta(minutes=1),
                    source_instance_id=instance,
                )
            )
            state["denied"].clear()
            capture(22)
            assert visible(keys[1]) is not None
            for frame in unknown:
                trigger(frame)
            assert visible(keys[1]) is not None
            state["rows"] = ["row-two"]
            absence = capture(32)
            assert (
                visible(keys[1]) is None
                and visible(keys[2]) is not None
                and visible(keys[0]) is not None
            )
            state["rows"] = ["row-one", "row-two"]
            capture(42)
            assert visible(keys[1]) is not None
            for frame in absence:
                trigger(frame)
            assert visible(keys[1]) is not None
            state["denied"]["/v1/data_sources/table-alpha/query"] = 403
            denied = capture(52)
            assert (
                visible(keys[1]) is None
                and visible(keys[2]) is None
                and visible(keys[0]) is not None
            )
            state["denied"].clear()
            capture(62)
            for frame in denied:
                trigger(frame)
            assert all(visible(key) is not None for key in keys)
            state["moved"]["row-one"] = "foreign-table"
            state["rows"] = ["row-two"]
            moved = capture(72)
            parent_points = [
                deserialize_raw_capture_message(frame.message)
                for frame in moved
                if deserialize_raw_capture_message(frame.message).resource_kind
                == "notion_data_source_parent_observation"
            ]
            assert parent_points
            assert (
                visible(keys[1]) is None
                and visible(keys[2]) is not None
                and visible(keys[0]) is not None
            )
            state["moved"].clear()
            state["rows"] = ["row-one", "row-two"]
            capture(82)
            for frame in moved:
                trigger(frame)
            assert all(visible(key) is not None for key in keys)
            state["denied"]["/v1/pages/peer"] = 403
            page_denied = capture(92)
            assert (
                visible(keys[0]) is None
                and visible(keys[1]) is not None
                and visible(keys[2]) is not None
            )
            state["denied"].clear()
            capture(102)
            for frame in page_denied:
                trigger(frame)
            assert all(visible(key) is not None for key in keys)
            assert {
                key: tuple(section.evidence_id for section in visible(key).sections) for key in keys
            } == before
            with aggregate() as connection:
                assert {
                    row[0]
                    for row in connection.execute(
                        "SELECT document_key FROM evidence.document_heads WHERE tenant_id=%s",
                        (tenant,),
                    ).fetchall()
                } == set(keys)
                assert connection.execute(
                    "SELECT bool_and(is_active) FROM evidence.document_heads WHERE tenant_id=%s",
                    (tenant,),
                ).fetchone() == (True,)
            assert (
                store.load(
                    connector_installation_id=connector, installation_generation=1
                ).snapshot.state.value
                == "healthy"
            )
            assert baseline
