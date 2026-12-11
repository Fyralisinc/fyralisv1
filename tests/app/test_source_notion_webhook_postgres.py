"""Actual bounded HTTP plus nonowner native lifecycle for configured Notion signal custody."""

import http.client
import json
import socket
import threading
from contextlib import contextmanager

import psycopg
import pytest
from pydantic import SecretStr

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_notion_webhook import NotionWebhookCustodyHandlerV1
from fyralis.app.webhook_ingress import (
    WebhookIngressV1,
    WebhookRouteBindingV1,
    build_webhook_ingress_server_v1,
)
from fyralis.connectors.notion.managed_types import managed_notion_scope_ids_v2
from fyralis.connectors.runtime import InMemoryRawObjectStore
from tests.connectors.test_notion_signed_event_signals import (
    INTEGRATION,
    OTHER,
    SUBSCRIPTION,
    TOKEN,
    WORKSPACE,
    authority,
    payload,
    signed,
)
from tests.deployment.test_database_access_postgres import _disposable_database


@contextmanager
def serve(handler):
    app = WebhookIngressV1([WebhookRouteBindingV1("/webhooks/notion", handler)])
    server = build_webhook_ingress_server_v1(app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:

        def post(body, signature=None, *, truncated=False):
            client = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
            try:
                client.request(
                    "POST",
                    "/webhooks/notion",
                    body=body,
                    headers={
                        "Content-Type": "application/json",
                        **({"Content-Length": str(len(body) + 1)} if truncated else {}),
                        "x-notion-signature": signature if signature is not None else signed(body),
                    },
                )
                if truncated:
                    client.sock.shutdown(socket.SHUT_WR)
                response = client.getresponse()
                result = response.status, response.read()
                return result
            finally:
                client.close()

        yield post
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


@pytest.mark.postgres
@pytest.mark.parametrize("managed", [False, True])
def test_configured_notion_http_custody_current_native_and_explicit_correction(tmp_path, managed):
    grant = authority(managed=managed)
    reference = SourceSecretReferenceV1(secret_id="secret://kubernetes/fixture/notion/pair")
    token = [TOKEN]
    current = [grant]
    mutation = [None]
    raw = json.dumps(payload()).encode()

    class Objects(InMemoryRawObjectStore):
        def put_if_absent(self, key, content, content_digest):
            receipt = super().put_if_absent(key, content, content_digest)
            callback, mutation[0] = mutation[0], None
            if callback is not None:
                callback()
            return receipt

    objects = Objects()
    with _disposable_database() as (dsn, roles, passwords):

        def connect():
            connection = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(connection, str(grant.tenant_id))
            return connection

        with connect() as connection:
            assert connection.execute("SELECT current_user").fetchone() == (
                roles["source-runtime"],
            )
        store = PostgresSourceConnectionStoreV1(connect, tenant_id=str(grant.tenant_id))
        source = SourceConnectionLifecycleV1(
            connector_installation_id=grant.connector_installation_id,
            installation_generation=grant.installation_generation,
            canary_item_limit=2,
            commit_transition=store.commit_transition,
        )
        generation = grant.installation_generation
        source.record_authorization_ready(
            installation_generation=generation, secret_reference=reference
        )
        source.record_authority_verified(
            installation_generation=generation, authority_reference=WORKSPACE
        )
        scopes = (
            managed_notion_scope_ids_v2(grant)
            if managed
            else tuple(sorted(p.page_id for p in grant.selected_pages))
        )
        source.record_scope_selected(installation_generation=generation, scope_ids=scopes)
        source.record_bounded_canary_passed(installation_generation=generation, item_count=1)
        source.record_ready(installation_generation=generation)
        source.activate(installation_generation=generation)
        source.record_initial_sync_healthy(installation_generation=generation)

        def resolve_token():
            if token[0] is None:
                raise ValueError("mounted verification token unavailable")
            return token[0]

        def handler():
            return NotionWebhookCustodyHandlerV1(
                tenant_id=str(grant.tenant_id),
                load_current_authority=lambda: current[0],
                load_lifecycle=lambda a: store.load(
                    connector_installation_id=a.connector_installation_id,
                    installation_generation=a.installation_generation,
                ),
                latest_generation=lambda connector: store.latest_generation(
                    connector_installation_id=connector, minimum_generation=generation
                ),
                source_secret_reference=reference,
                resolve_verification_token=resolve_token,
                expected_workspace_id=WORKSPACE,
                expected_integration_id=INTEGRATION,
                expected_subscription_id=SUBSCRIPTION,
                objects=objects,
            )

        with serve(handler()) as post:
            assert post(raw, "sha256=" + "0" * 64) == (503, b"")
            token[0] = None
            assert post(raw) == (503, b"")
            token[0] = TOKEN
            invalid = payload()
            invalid["entity"]["id"] = OTHER
            assert post(json.dumps(invalid).encode()) == (503, b"")
            current[0] = grant.model_copy(update={"tenant_id": "foreign-tenant"})
            assert post(raw) == (503, b"")
            current[0] = grant
            source.pause(installation_generation=generation)
            assert post(raw) == (503, b"")
            assert objects.write_count == 0
            source.resume_to_ready(installation_generation=generation)
            source.activate(installation_generation=generation)
            assert post(raw, truncated=True) == (
                400,
                b"incomplete request body; resend the complete request\n",
            )
            assert objects.write_count == 0
            assert post(raw) == (200, b"")
            assert objects.write_count == 1
            assert post(raw) == (200, b"") and objects.write_count == 1
            # Native pause during durable put retains failed attempt, never successful ack.
            mutation[0] = lambda: source.pause(installation_generation=generation)
            assert post(raw) == (503, b"")
            source.resume_to_ready(installation_generation=generation)
            source.activate(installation_generation=generation)
            assert post(raw) == (200, b"")
            mutation[0] = lambda: token.__setitem__(0, SecretStr("replacement-verification-token"))
            assert post(raw) == (503, b"")
            token[0] = TOKEN
            assert post(raw) == (200, b"")
        # New HTTP server+handler instance has no local replay cache; same sealed object reused.
        with serve(handler()) as post:
            assert post(raw) == (200, b"") and objects.write_count == 1
            source.disconnect(installation_generation=generation)
            store.start_successor(
                connector_installation_id=grant.connector_installation_id,
                predecessor_generation=generation,
            )
            assert post(raw) == (503, b"")  # Retained predecessor artifact is not fallback.
            assert objects.write_count == 1
        with connect() as connection:
            assert connection.execute(
                "SELECT count(*) FROM connector_runtime.raw_capture_attempts WHERE tenant_id=%s",
                (str(grant.tenant_id),),
            ).fetchone() == (0,)
        assert json.loads(next(iter(objects._objects.values())))["canonical_eligible"] is False
