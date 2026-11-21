"""Fireflies native reviewed canary counts hydrated human transcript bodies, not inventory."""

import json
from urllib.parse import urlencode

import psycopg
import pytest

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_credential_custody import SourceOnboardingCredentialEntryV1
from fyralis.app.source_onboarding_fireflies import (
    FIREFLIES_ONBOARDING_FIELDS_V1,
    FirefliesMachineCredentialOperationsV1,
)
from fyralis.app.source_onboarding_fireflies_canary import FirefliesPreviewCanaryReceiptV1
from fyralis.app.source_onboarding_machine import MachineCredentialSourceOnboardingBridgeV1
from fyralis.app.source_onboarding_machine_http import MachineCredentialSourceOnboardingHttpApp
from fyralis.app.source_onboarding_machine_recovery import (
    MachineCredentialRecoveryStoreV1,
    MachineProviderArtifactStoreV1,
)
from fyralis.connectors import FirefliesInstallationConfigV1
from tests.app.test_source_onboarding_machine import Store
from tests.connectors.test_fireflies_governed_acquisition import NOW, _fixture, _mock_graphql
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
def test_fireflies_native_empty_canary_rejects_inventory_without_body(tmp_path):
    empty = json.loads(_fixture("transcript_full.json"))
    empty["data"]["transcript"]["sentences"] = None
    page = b'{"data":{"transcripts":[{"date":1793214000000,"id":"meeting-synthetic-001"}]}}'
    responses = [
        (200, {}, _fixture("user.json")),
        (200, {}, _fixture("user.json")),
        (200, {}, page),
        (200, {}, _fixture("user.json")),
        (200, {}, json.dumps(empty).encode()),
    ]
    with (
        _mock_graphql(responses) as (url, requests),
        _disposable_database() as (dsn, roles, passwords),
    ):

        def connect():
            value = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(value, "tenant-synthetic")
            assert value.info.transaction_status.name == "IDLE"
            return value

        store = PostgresSourceConnectionStoreV1(connect, tenant_id="tenant-synthetic")
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id="fireflies-native-canary",
            installation_generation=1,
            canary_item_limit=2,
            commit_transition=store.commit_transition,
        )
        credentials = Store()
        artifacts = MachineProviderArtifactStoreV1(
            disabled_path=tmp_path / "disabled.json",
            enabled_path=tmp_path / "enabled.json",
            canary_path=tmp_path / "canary.json",
        )

        def operations():
            return FirefliesMachineCredentialOperationsV1(
                tenant_id="tenant-synthetic",
                source_instance_id="fireflies:synthetic",
                connector_installation_id="fireflies-native-canary",
                installation_generation=1,
                credential_variable_name="TEST_FIREFLIES_TOKEN",
                webhook_signing_secret_variable_name="TEST_WEBHOOK_TOKEN",
                webhook_resend_on_change=True,
                api_url=url,
                resolve_secret=lambda reference: credentials.credential,
                write_disabled=artifacts.write_disabled,
                write_enabled=artifacts.write_enabled,
                load_disabled=lambda: artifacts.load_disabled(FirefliesInstallationConfigV1),
                canary_directory=tmp_path / "canary-preview",
                load_canary=lambda: artifacts.load_canary(FirefliesPreviewCanaryReceiptV1),
                persist_canary=artifacts.write_canary,
                now=lambda: NOW,
            )

        def application(ops, lifecycle):
            bridge = MachineCredentialSourceOnboardingBridgeV1(
                source_key="fireflies",
                lifecycle=lifecycle,
                credential_entry=SourceOnboardingCredentialEntryV1(
                    source_key="fireflies",
                    lifecycle=lifecycle,
                    store=credentials,
                    resolve_credential=lambda reference: credentials.credential,
                ),
                verify=ops.verify,
                bind_scope=ops.bind_scope,
                run_canary=ops.run_canary,
                activate=ops.activate,
                recovery_store=MachineCredentialRecoveryStoreV1(tmp_path / "recovery.json"),
                recover=ops.recover,
            )
            return MachineCredentialSourceOnboardingHttpApp(
                bridge,
                source_key="fireflies",
                source_name="Fireflies",
                credential_label="API token",
                credential_help_text="Use read-only approved Fireflies authority.",
                credential_help_url="https://guide.fireflies.ai/",
                fields=FIREFLIES_ONBOARDING_FIELDS_V1,
                installation_generation=1,
                origin="https://fyralis.example",
                canary_summary=ops.preview_summary,
                canary_failure=ops.preview_failure,
                validate_canary=ops.validate_canary,
            )

        ops = operations()
        app = application(ops, lifecycle)

        def post(path, **values):
            return app.handle(
                "POST",
                path,
                {
                    "origin": "https://fyralis.example",
                    "content-type": "application/x-www-form-urlencoded",
                },
                urlencode({"csrf_token": "csrf", "generation": "1", **values}, doseq=True).encode(),
                csrf_token="csrf",
            )

        assert (
            post(
                "/credentials", credential="synthetic-token", coverage_mode="principal_accessible"
            ).status
            == 303
        )
        assert post("/selection", resource_id="coverage:unreviewed").status == 400
        assert lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED
        assert len(requests) == 1
        assert post("/selection", resource_id="coverage:principal_accessible").status == 303
        assert post("/canary", generation="2").status == 400
        assert len(requests) == 1
        result = post("/canary")
        assert result.status == 400
        assert lifecycle.snapshot.state is SourceConnectionStateV1.SCOPE_SELECTED
        assert not (tmp_path / "enabled.json").exists()
        assert b"Complete or share a transcript" in result.body
        assert len(requests) == 5
        # Explicit correction: the reviewed page now includes a second, complete body.
        full = json.loads(_fixture("transcript_full.json"))
        full["data"]["transcript"]["id"] = "meeting-synthetic-002"
        full["data"]["transcript"]["title"] = "Review <fixture>"
        page_two = (
            b'{"data":{"transcripts":[{"date":1793214000000,"id":"meeting-synthetic-001"},'
            b'{"date":1793214000000,"id":"meeting-synthetic-002"}]}}'
        )
        responses.extend(
            [
                (200, {}, _fixture("user.json")),
                (200, {}, page_two),
                (200, {}, _fixture("user.json")),
                (200, {}, json.dumps(empty).encode()),
                (200, {}, _fixture("user.json")),
                (200, {}, json.dumps(full).encode()),
            ]
        )
        assert post("/canary").status == 303
        assert lifecycle.snapshot.state is SourceConnectionStateV1.CANARY_PASSED
        assert lifecycle.snapshot.canary_item_count == 1
        receipt = artifacts.load_canary(FirefliesPreviewCanaryReceiptV1)
        assert receipt.candidate_count == 2 and receipt.empty_count == 1
        assert (
            receipt.item_count == 1
            and receipt.sentence_count > 0
            and not receipt.canonical_eligible
        )
        assert len(requests) == 11
        assert all(
            request["variables"]["limit"] == 2
            for request in requests
            if request["operationName"] == "FyralisFirefliesTranscriptsV1"
        )
        preview = app.handle("GET", "/", {}, b"", csrf_token="csrf").body
        assert (
            b"Verified 1 human transcript body" in preview and b"Review &lt;fixture&gt;" in preview
        )
        assert b"synthetic-token" not in preview
        # No production custody/checkpoint/canonical path was used by the disabled preview.
        with psycopg.connect(dsn) as administrator:
            assert administrator.execute(
                "SELECT count(*) FROM evidence.items WHERE tenant_id='tenant-synthetic'"
            ).fetchone() == (0,)
            assert administrator.execute(
                "SELECT count(*) FROM connector_runtime.raw_capture_attempts "
                "WHERE tenant_id='tenant-synthetic'"
            ).fetchone() == (0,)
        restored = store.load(
            connector_installation_id="fireflies-native-canary", installation_generation=1
        )
        recovered_ops = operations()
        app = application(recovered_ops, restored)
        assert post("/ready").status == 303
        assert restored.snapshot.state is SourceConnectionStateV1.READY
        assert not (tmp_path / "enabled.json").exists()
        artifacts.write_canary(receipt.model_copy(update={"sentence_count": 0}))
        assert post("/activate").status == 400
        responses.extend(
            [
                (200, {}, _fixture("user.json")),
                (200, {}, page_two),
                (200, {}, _fixture("user.json")),
                (200, {}, json.dumps(empty).encode()),
                (200, {}, _fixture("user.json")),
                (200, {}, json.dumps(full).encode()),
            ]
        )
        assert post("/repeat-canary").status == 303
        assert restored.snapshot.state is SourceConnectionStateV1.CANARY_PASSED
        assert post("/activate").status == 400
        assert post("/ready").status == 303
        assert post("/activate").status == 303
        assert post("/repeat-canary").status == 400
        assert restored.snapshot.state is SourceConnectionStateV1.ACTIVE
        assert artifacts.load_enabled(FirefliesInstallationConfigV1).enabled
        assert len(requests) == 17
        # A body receipt is mandatory across restart; old inventory-only success cannot activate.
        artifacts.write_canary(
            receipt.model_copy(update={"sentence_count": receipt.sentence_count + 1})
        )
        invalid_ops = operations()
        invalid_ops.recover(
            restored.snapshot.secret_reference,
            {"coverage_mode": "principal_accessible"},
            restored.snapshot.authority_reference,
            restored.snapshot.selected_scope_ids,
            1,
        )
        with pytest.raises(ValueError, match="fresh body sample"):
            invalid_ops.activate(
                restored.snapshot.secret_reference,
                restored.snapshot.authority_reference,
                restored.snapshot.selected_scope_ids,
            )
        assert len(requests) == 17
