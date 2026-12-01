"""Private Figma/Grafana canary correction through actual native role and shared HTTP lifecycle."""

import json
from urllib.parse import urlencode

import psycopg
import pytest

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_credential_custody import SourceOnboardingCredentialEntryV1
from fyralis.app.source_onboarding_figma import FIGMA_ONBOARDING_FIELDS_V1
from fyralis.app.source_onboarding_grafana import GRAFANA_ONBOARDING_FIELDS_V1
from fyralis.app.source_onboarding_machine import MachineCredentialSourceOnboardingBridgeV1
from fyralis.app.source_onboarding_machine_http import MachineCredentialSourceOnboardingHttpApp
from fyralis.app.source_onboarding_machine_recovery import (
    MachineCredentialRecoveryRecordV1,
    MachineCredentialRecoveryStoreV1,
)
from fyralis.connectors import FigmaAuthorityV1, GrafanaInstallationConfigV1
from tests.app.test_figma_grafana_sdk_native_transport_postgres import source_connection
from tests.app.test_figma_private_body_canary import setup_ops
from tests.app.test_grafana_private_canary import fixture as grafana_fixture
from tests.app.test_source_onboarding_machine import Store
from tests.connectors.test_figma_native import FILE
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
@pytest.mark.parametrize("source", ("figma", "grafana"))
def test_native_private_canary_wrong_request_corrects_and_activates_without_raw_or_canonical_writes(
    monkeypatch, tmp_path, source
):
    if source == "figma":
        (
            ops,
            reference,
            authority,
            scopes,
            objects,
            broker,
            opener,
            _canaries,
            enabled,
            values,
            create,
            artifacts,
        ) = setup_ops(monkeypatch, tmp_path, folder=True, empty=True)
        config = artifacts.load_disabled(FigmaAuthorityV1)
        # verify() above consumed the first empty inventory; use the remaining empty inventory.
        opener.responses = opener.responses[:1]
    else:
        ops, reference, scopes, opener, artifacts, enabled, create, values, responses = (
            grafana_fixture(monkeypatch, tmp_path, wrong=True)
        )
        config = artifacts.load_disabled(GrafanaInstallationConfigV1)
        authority = "org:42"
    with _disposable_database() as (dsn, roles, passwords):
        connect = source_connection(dsn, roles, passwords, config.tenant_id)
        store = PostgresSourceConnectionStoreV1(connect, tenant_id=config.tenant_id)
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=config.connector_installation_id,
            installation_generation=config.installation_generation,
            canary_item_limit=2,
            commit_transition=store.commit_transition,
        )
        g = config.installation_generation
        lifecycle.record_authorization_ready(installation_generation=g, secret_reference=reference)
        lifecycle.record_authority_verified(
            installation_generation=g, authority_reference=authority
        )
        lifecycle.record_scope_selected(installation_generation=g, scope_ids=scopes)

        recovery = MachineCredentialRecoveryStoreV1(tmp_path / "native-recovery.json")
        recovery.save(
            MachineCredentialRecoveryRecordV1(
                source_key=source,
                connector_installation_id=config.connector_installation_id,
                installation_generation=g,
                setup_values=tuple(values.items()),
                authority_reference=authority,
                discovered_scopes=tuple((scope, scope) for scope in scopes),
                selected_scope_ids=scopes,
            )
        )

        def application(ops, lifecycle):
            bridge = MachineCredentialSourceOnboardingBridgeV1(
                source_key=source,
                lifecycle=lifecycle,
                credential_entry=SourceOnboardingCredentialEntryV1(
                    source_key=source, lifecycle=lifecycle, store=Store()
                ),
                verify=ops.verify,
                bind_scope=ops.bind_scope,
                run_canary=ops.run_canary,
                activate=ops.activate,
                recovery_store=recovery,
                recover=ops.recover,
            )
            return MachineCredentialSourceOnboardingHttpApp(
                bridge,
                source_key=source,
                source_name=source.title(),
                credential_label="API token",
                credential_help_text="Read only source authority.",
                credential_help_url="https://example.com/official",
                fields=FIGMA_ONBOARDING_FIELDS_V1
                if source == "figma"
                else GRAFANA_ONBOARDING_FIELDS_V1,
                installation_generation=g,
                origin="https://fyralis.example",
                canary_summary=ops.preview_summary,
                canary_failure=ops.preview_failure,
                validate_canary=ops.validate_canary,
            )

        app = application(ops, lifecycle)

        def post(path):
            return app.handle(
                "POST",
                path,
                {
                    "origin": "https://fyralis.example",
                    "content-type": "application/x-www-form-urlencoded",
                },
                urlencode({"csrf_token": "csrf", "generation": str(g)}).encode(),
                csrf_token="csrf",
            )

        assert post("/canary").status == 400
        assert lifecycle.snapshot.state is SourceConnectionStateV1.SCOPE_SELECTED and not enabled
        if source == "figma":
            corrected_responses = [
                (
                    200,
                    {},
                    b'{"name":"Corrected folder","files":[{"key":"Child","name":"File",'
                    b'"last_modified":"2026-11-16T00:00:00Z"}]}',
                ),
                (200, {}, FILE),
            ]
        else:
            corrected_responses = responses()
        opener.responses = list(corrected_responses)
        assert post("/canary").status == 303
        assert lifecycle.snapshot.state is SourceConnectionStateV1.CANARY_PASSED
        assert lifecycle.snapshot.canary_item_count == (1 if source == "figma" else 0)
        preview = app.handle("GET", "/", {}, b"", csrf_token="csrf").body
        assert (
            (b"complete Figma file body" in preview)
            if source == "figma"
            else (b"Configuration-only preview" in preview)
        )
        assert b"synthetic-token" not in preview
        with psycopg.connect(dsn) as administrator:
            assert administrator.execute(
                "SELECT count(*) FROM evidence.items WHERE tenant_id=%s", (config.tenant_id,)
            ).fetchone() == (0,)
            assert administrator.execute(
                "SELECT count(*) FROM connector_runtime.raw_capture_attempts WHERE tenant_id=%s",
                (config.tenant_id,),
            ).fetchone() == (0,)
        restored = store.load(
            connector_installation_id=config.connector_installation_id, installation_generation=g
        )
        restarted = create()
        restarted.recover(reference, values, authority, scopes, restored.snapshot.canary_item_count)
        app = application(restarted, restored)
        before = len(opener.requests)
        assert post("/ready").status == 303
        # The saved private proof is corrupt after READY; repair must remain explicit,
        # bounded and preactivation, then invalidate the old review.
        proof_path = tmp_path / "canary.json"
        if not proof_path.exists():
            proof_path = artifacts._canary_path
        proof = json.loads(proof_path.read_bytes())
        proof["capture_digest"] = "0" * 64
        proof_path.write_text(json.dumps(proof))
        proof_path.chmod(0o600)
        assert post("/activate").status == 400 and not enabled
        assert b"/repeat-canary" in app.handle("GET", "/", {}, b"", csrf_token="csrf").body
        opener.responses = list(corrected_responses)
        original_canary = app._bridge._run_private_canary

        def observed_canary(*arguments):
            persisted = store.load(
                connector_installation_id=config.connector_installation_id,
                installation_generation=g,
            )
            assert persisted.snapshot.state is SourceConnectionStateV1.CANARY_PASSED
            return original_canary(*arguments)

        app._bridge._run_private_canary = observed_canary
        assert post("/repeat-canary").status == 303
        assert restored.snapshot.state is SourceConnectionStateV1.CANARY_PASSED
        assert post("/activate").status == 400 and not enabled
        assert post("/ready").status == 303
        before = len(opener.requests)
        assert post("/activate").status == 303
        assert restored.snapshot.state is SourceConnectionStateV1.ACTIVE
        assert enabled[-1].enabled and len(opener.requests) == before
        if source == "figma":
            assert objects.write_count == broker.publish_count == 0
