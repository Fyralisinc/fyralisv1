"""Guided bootstrap core through actual HTTP/native nonce custody; no provider operations."""

import base64
import http.client
import json
import threading
from contextlib import contextmanager
from datetime import timedelta
from urllib.parse import urlsplit

import psycopg
import pytest
from pydantic import SecretStr

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.notion_webhook_setup import NotionWebhookSetupV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_credential_custody import (
    KubernetesSecretTargetV1,
    KubernetesSourceCredentialStoreV1,
)
from fyralis.app.webhook_ingress import (
    WebhookIngressV1,
    WebhookRouteBindingV1,
    build_webhook_ingress_server_v1,
)
from fyralis.foundation import FrozenClock
from tests.connectors.test_notion_governed_acquisition import NOW
from tests.connectors.test_notion_signed_event_signals import (
    INTEGRATION,
    SUBSCRIPTION,
    TOKEN,
    WORKSPACE,
    authority,
    payload,
    signed,
)
from tests.deployment.test_database_access_postgres import _disposable_database


@contextmanager
def callback_server(core, url):
    path = urlsplit(url.get_secret_value()).path
    nonce = SecretStr(path.rsplit("/", 1)[1])

    def receive(request):
        signature = next(
            (v for k, v in request.headers.items() if k.casefold() == "x-notion-signature"), None
        )
        return (
            core.receive_verification(nonce, request.body)
            if signature is None
            else core.receive_probe(nonce, request.body, signature)
        )

    server = build_webhook_ingress_server_v1(
        WebhookIngressV1([WebhookRouteBindingV1(path, receive)])
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:

        def post(body, signature=None):
            client = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
            try:
                headers = {"Content-Type": "application/json"}
                if signature is not None:
                    headers["X-Notion-Signature"] = signature
                client.request("POST", path, body=body, headers=headers)
                response = client.getresponse()
                assert response.read() == b""
                return response.status
            finally:
                client.close()

        yield post
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


@pytest.mark.postgres
def test_guided_bootstrap_native_http_failure_correction_restart_and_successor(tmp_path):
    grant = authority()
    clock = FrozenClock(NOW)
    operator = [True]
    fail_patch, patch_calls, secret_bytes, mounted = [False], [], [b""], [b""]
    target = KubernetesSecretTargetV1("fixture", "notion-webhook-signing", "verification_token")
    reference = SourceSecretReferenceV1(secret_id="secret://kubernetes/fixture/notion/pair")
    initial = json.dumps({"verification_token": TOKEN.get_secret_value()}).encode()
    probe = json.dumps(payload()).encode()

    def require_operator():
        if not operator[0]:
            raise PermissionError("authenticated operator required")

    def patch(*, target: KubernetesSecretTargetV1, merge_patch: bytes):
        patch_calls.append(target)
        if fail_patch[0]:
            raise OSError("synthetic external failure")
        assert target.secret_name == "notion-webhook-signing"
        secret_bytes[0] = base64.b64decode(json.loads(merge_patch)["data"][target.secret_key])

    credentials = KubernetesSourceCredentialStoreV1(
        targets={"notion_webhook": target}, patch_secret=patch
    )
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
        generation = grant.installation_generation
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=grant.connector_installation_id,
            installation_generation=generation,
            canary_item_limit=1,
            commit_transition=store.commit_transition,
        )
        lifecycle.record_authorization_ready(
            installation_generation=generation, secret_reference=reference
        )
        lifecycle.record_authority_verified(
            installation_generation=generation, authority_reference=WORKSPACE
        )
        lifecycle.record_scope_selected(
            installation_generation=generation,
            scope_ids=tuple(sorted(p.page_id for p in grant.selected_pages)),
        )
        lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=1)
        lifecycle.record_ready(installation_generation=generation)
        lifecycle.activate(installation_generation=generation)

        def current():
            native = store.load(
                connector_installation_id=grant.connector_installation_id,
                installation_generation=generation,
            )
            if (
                native is None
                or native.snapshot.state
                not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
                or store.latest_generation(
                    connector_installation_id=grant.connector_installation_id,
                    minimum_generation=generation,
                )
                != generation
            ):
                raise PermissionError("source is not currently approved")
            assert native.snapshot.authority_reference == grant.workspace_id
            assert native.snapshot.selected_scope_ids == tuple(
                sorted(p.page_id for p in grant.selected_pages)
            )
            return grant

        def compose(origin="https://callbacks.example.test"):
            return NotionWebhookSetupV1(
                state_root=tmp_path / "setup",
                load_current_authority=current,
                nonce_store=lambda a: store.oauth_state_store(
                    source_key="notion_webhook_bootstrap",
                    connector_installation_id=a.connector_installation_id,
                    installation_generation=a.installation_generation,
                ),
                credential_store=credentials,
                resolve_verification_token=lambda: SecretStr(mounted[0].decode()),
                require_operator=require_operator,
                public_base_url=origin,
                clock=clock,
            )

        core = compose()
        with pytest.raises(ValueError, match="unavailable"):
            compose(None).begin()
        operator[0] = False
        with pytest.raises(PermissionError):
            core.begin()
        operator[0] = True
        superseded = core.begin()
        failed = core.begin()
        with callback_server(core, superseded) as post:
            assert post(initial) == 503 and not patch_calls
        fail_patch[0] = True
        with callback_server(core, failed) as post:
            assert post(initial) == 503
            assert post(initial) == 503 and len(patch_calls) == 1
        # Recomposition cannot blindly retry an ambiguous consumed request.
        core = compose()
        with callback_server(core, failed) as post:
            assert post(initial) == 503 and len(patch_calls) == 1
        fail_patch[0] = False
        expired = core.begin()
        clock._instant = NOW + timedelta(minutes=11)
        with callback_server(core, expired) as post:
            assert post(initial) == 503 and len(patch_calls) == 1
        clock._instant = NOW
        url = core.begin()
        with callback_server(core, url) as post:
            assert post(probe, signed(probe)) == 503  # No unsigned token captured yet.
            assert post(initial) == 200 and len(patch_calls) == 2
            assert post(initial) == 503  # One-use even before mount convergence.
            _value, fingerprint = core.candidate()
            with pytest.raises(ValueError, match="mounted"):
                core.reveal_candidate_token(expected_candidate_digest=fingerprint)
            mounted[0] = secret_bytes[0]
            operator[0] = False
            with pytest.raises(PermissionError):
                core.reveal_candidate_token(expected_candidate_digest=fingerprint)
            operator[0] = True
            assert core.reveal_candidate_token(expected_candidate_digest=fingerprint) == TOKEN
            assert post(probe, signed(probe)) == 503  # Human Notion Verify confirmation required.
            with pytest.raises(ValueError):
                core.confirm_provider_verified(expected_candidate_digest="0" * 64)
            core.confirm_provider_verified(expected_candidate_digest=fingerprint)
            assert post(probe, "sha256=" + "0" * 64) == 503
            assert post(probe, signed(probe)) == 200
            candidate, fingerprint = core.candidate()
            assert (
                candidate.integration_id == INTEGRATION
                and candidate.subscription_id == SUBSCRIPTION
            )
            with pytest.raises(ValueError, match="reviewed"):
                core.configured_pins()
            operator[0] = False
            with pytest.raises(PermissionError):
                core.review_probe(expected_candidate_digest=fingerprint)
            operator[0] = True
            core.review_probe(expected_candidate_digest=fingerprint)
        # Reviewed setup survives restart/TTL; only exact generation/token permits use.
        core = compose()
        clock._instant = NOW + timedelta(hours=1)
        assert core.configured_pins() == (INTEGRATION, SUBSCRIPTION)
        for path in (tmp_path / "setup").rglob("*"):
            if path.is_file():
                raw = path.read_bytes()
                assert TOKEN.get_secret_value().encode() not in raw
                assert url.get_secret_value().rsplit("/", 1)[1].encode() not in raw
                assert not path.stat().st_mode & 0o077
        with connect() as connection:
            rows = connection.execute(
                "SELECT state_digest FROM connector_runtime.source_oauth_authorization_states "
                "WHERE tenant_id=%s AND source_key='notion_webhook_bootstrap'",
                (str(grant.tenant_id),),
            ).fetchall()
            assert rows and all(len(row[0]) == 64 for row in rows)
            assert connection.execute(
                "SELECT count(*) FROM connector_runtime.raw_capture_attempts WHERE tenant_id=%s",
                (str(grant.tenant_id),),
            ).fetchone() == (0,)
        clock._instant = NOW
        stale = core.begin()
        lifecycle.disconnect(installation_generation=generation)
        store.start_successor(
            connector_installation_id=grant.connector_installation_id,
            predecessor_generation=generation,
        )
        with callback_server(core, stale) as post:
            assert post(initial) == 503 and len(patch_calls) == 2
        with pytest.raises(PermissionError):
            core.configured_pins()
