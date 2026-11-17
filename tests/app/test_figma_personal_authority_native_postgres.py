"""Personal selected-resource correction and source-local artifact fencing are native."""

import base64
import json
from datetime import UTC, datetime
from types import SimpleNamespace
from urllib.parse import urlencode

import pytest
from psycopg.conninfo import make_conninfo
from pydantic import SecretStr

from fyralis.app import source_poll_runtime_environment as poll
from fyralis.app.figma_authority import _load_figma_artifact, load_current_figma_configuration_v1
from fyralis.app.source_activation_figma import FigmaActivationBindingProviderV1
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_machine_runtime import (
    FigmaSourceOnboardingRuntimeConfigV1,
    compose_machine_source_onboarding_runtime_v1,
)
from fyralis.connectors.figma import FigmaAuthorityV1, native
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
)
from fyralis.foundation import FrozenClock
from tests.app.test_figma_grafana_sdk_native_transport_postgres import HttpOpener, source_connection
from tests.app.test_source_activation_supervisor import Runner
from tests.app.test_source_poll_runtime_environment import _role_environment
from tests.connectors.test_figma_native import FILE
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
def test_personal_authority_cold_verified_selection_corrects_and_bad_artifact_keeps_plan_peer(
    tmp_path, monkeypatch
):
    with _disposable_database() as (dsn, roles, passwords):
        connect = source_connection(dsn, roles, passwords, "tenant-personal-qualification")
        store = PostgresSourceConnectionStoreV1(connect, tenant_id="tenant-personal-qualification")
        opener = HttpOpener([(200, {}, FILE)] * 4)
        monkeypatch.setattr(native, "build_opener", lambda *_: opener)
        quota_response = (
            429,
            {
                "Retry-After": "353149",
                "X-Figma-Plan-Tier": "starter",
                "X-Figma-Rate-Limit-Type": "low",
                "X-Figma-Upgrade-Link": "https://untrusted.example/token",
            },
            b'{"private":"never display"}',
        )
        configs = []
        for token_kind in ("personal_access_token", "plan_access_token"):
            name = token_kind.split("_")[0]
            config = FigmaSourceOnboardingRuntimeConfigV1(
                source_instance_id=f"figma:{name}",
                connector_installation_id=f"figma-{name}",
                installation_generation=1,
                canary_item_limit=1,
                secret_namespace="qualification",
                secret_name=f"figma-{name}",
                secret_mount_root=tmp_path / name / "mount",
                artifact_directory=tmp_path / name / "artifacts",
                required_compartments=frozenset({"qualification"}),
                operator_id="personal-user",
                cycle_id="a" * 32,
                webhook_secret_namespace="qualification",
                webhook_secret_name=f"figma-{name}-webhook",
                webhook_secret_mount_root=tmp_path / name / "webhook",
            )
            config.secret_mount_root.mkdir(parents=True)
            config.webhook_secret_mount_root.mkdir()
            configs.append(config)

            def patch(*, target, merge_patch, config=config):
                mount = (
                    config.secret_mount_root
                    if target.secret_name == config.secret_name
                    else config.webhook_secret_mount_root
                )
                (mount / target.secret_key).write_bytes(
                    base64.b64decode(json.loads(merge_patch)["data"][target.secret_key])
                )

            def compose(config=config, patch=patch):
                return compose_machine_source_onboarding_runtime_v1(
                    config,
                    tenant_id="tenant-personal-qualification",
                    origin="https://localhost:8790",
                    store=store,
                    patch_secret=patch,
                )

            opener.responses = [quota_response, (200, {}, FILE), quota_response, (200, {}, FILE)]
            app = compose()

            def post(path, **fields):
                return app.mounted_app.handle(  # noqa: B023 - explicit restart rebinds app within this loop
                    "POST",
                    path,
                    {
                        "origin": "https://localhost:8790",
                        "content-type": "application/x-www-form-urlencoded",
                    },
                    urlencode(dict(csrf_token="csrf", generation=1, **fields), doseq=True).encode(),
                    csrf_token="csrf",
                )

            page = app.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf").body
            assert (
                b"selected resources" in page
                and b"does not establish organization coverage" in page
            )
            fields = dict(
                token_kind=token_kind,
                credential_expires_on="2026-12-07",
                resource_urls="https://figma.com/design/Selected/Name",
                credential="synthetic-token",
            )
            assert post("/credentials", **fields).status == 400
            assert not opener.requests or name == "plan"
            current = store.load(
                connector_installation_id=config.connector_installation_id,
                installation_generation=1,
            )
            assert current is None  # missing required confirmation is rejected before custody
            blocked = post("/credentials", **fields, organization_authority_confirmed="yes")
            assert blocked.status == 400
            assert b"quota" in blocked.body and b"353149" in blocked.body
            assert b"untrusted" not in blocked.body and b"never display" not in blocked.body
            assert b"Check its permissions or replace" not in blocked.body
            before_cold = len(opener.requests)
            app = compose()  # explicit wait/eligibility is simulated solely at socket seam
            assert len(opener.requests) == before_cold
            opener.responses.insert(0, quota_response)
            saved_blocked = post("/verify-saved")
            assert saved_blocked.status == 400 and b"353149" in saved_blocked.body
            assert b"Check its permissions or replace" not in saved_blocked.body
            assert post("/verify-saved").status == 303
            before_selection_requests = len(opener.requests)
            app = compose()  # cold AUTHORITY_VERIFIED restores only durable verified scopes
            assert len(opener.requests) == before_selection_requests
            assert post("/selection", resource_id="file:Unapproved").status == 400
            assert (
                store.load(
                    connector_installation_id=config.connector_installation_id,
                    installation_generation=1,
                ).snapshot.state
                is SourceConnectionStateV1.AUTHORITY_VERIFIED
            )
            assert post("/selection", resource_id="file:Selected").status == 303
            assert len(opener.requests) == before_selection_requests
            disabled = FigmaAuthorityV1.model_validate_json(config.artifact_paths()[1].read_bytes())
            assert disabled.token_kind == token_kind and disabled.file_keys == ("Selected",)
            assert not disabled.project_ids and not disabled.webhook_ids
            assert (
                "personal-access-qualification" in disabled.organization_attestation_reference
            ) == (name == "personal")
            blocked = post("/canary")
            assert blocked.status == 400 and b"quota" in blocked.body and b"353149" in blocked.body
            assert post("/canary").status == 303  # explicit corrected/fake eligible response
            app = (
                compose()
            )  # current private proof and selected resource survive cold reconstruction
            assert post("/ready").status == 303
            assert post("/activate").status == 303
        assert len(opener.requests) == 10

        # Actual poll composition discovers both native sources; only runner execution is replaced.
        runtime = SimpleNamespace(
            tenant_id="tenant-personal-qualification",
            jira=None,
            github=None,
            telegram=None,
            slack_notion=None,
            google_workspace=None,
            machine_sources=tuple(configs),
        )
        monkeypatch.setattr(poll, "load_source_onboarding_runtime_config_v1", lambda _: runtime)
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        monkeypatch.setattr(poll, "S3RawObjectStore", lambda *_: objects)
        monkeypatch.setattr(poll, "KafkaConfirmedPublisher", lambda *_, **__: broker)
        runners, supervisors = {}, []

        def build(self, authority):
            runner = Runner(complete_backfill=True)
            runners[authority.connector_installation_id] = runner
            return runner

        actual_build = FigmaActivationBindingProviderV1._build
        monkeypatch.setattr(FigmaActivationBindingProviderV1, "_build", build)
        supervisor_type = poll.SourceActivationSupervisorV1

        def capture(*args, **kwargs):
            supervisor = supervisor_type(*args, **kwargs)
            supervisors.append(supervisor)
            return supervisor

        monkeypatch.setattr(poll, "SourceActivationSupervisorV1", capture)
        env = dict(
            _role_environment(enabled=True),
            FYRALIS_DATABASE_URL=make_conninfo(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            ),
            FYRALIS_SOURCE_ONBOARDING_CONFIG="/protected/onboarding.json",
            FYRALIS_ACQUISITION_OWNER_ID="figma-fault",
            FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS="unused:9093",
            FYRALIS_RAW_S3_BUCKET="unused",
            FYRALIS_RAW_S3_REGION="us-east-1",
            FYRALIS_RAW_S3_RETENTION_CLASS="raw-30d",
        )
        poll.compose_environment_source_poll_role_process(
            env,
            clock=FrozenClock(datetime.now(UTC)),
            shutdown_requested=lambda: True,
            idle_wait=lambda: None,
            readiness=lambda: True,
        )
        bad = configs[0].artifact_paths()[2]
        original = bad.read_bytes()
        # Known unsafe/malformed file faults are typed; unrelated ValueError stays unclassified.
        bad.chmod(0o644)
        with pytest.raises(PermissionError):
            _load_figma_artifact(bad)
        bad.chmod(0o600)
        bad.write_bytes(b'{"broken":')
        with pytest.raises(PermissionError):
            _load_figma_artifact(bad)
        assert supervisors[-1].process_once() == 1
        assert runners[configs[1].connector_installation_id].calls == 1
        assert (
            store.load(
                connector_installation_id=configs[0].connector_installation_id,
                installation_generation=1,
            ).snapshot.state
            is SourceConnectionStateV1.ACTION_REQUIRED
        )
        assert (
            store.load(
                connector_installation_id=configs[1].connector_installation_id,
                installation_generation=1,
            ).snapshot.state
            is SourceConnectionStateV1.HEALTHY
        )
        assert len(opener.requests) == 10 and not broker.messages
        bad.write_bytes(original)  # restoring bytes alone must not clear the durable source fence
        assert supervisors[-1].process_once() == 1
        assert runners[configs[1].connector_installation_id].calls == 2

        # The actual SDK's long 429 is terminal review-required, not a raised retry budget.
        monkeypatch.setattr(FigmaActivationBindingProviderV1, "_build", actual_build)
        current = configs[1]
        state = PostgresAcquisitionState(connect)
        opener.responses = [quota_response]

        def quota_provider():
            return FigmaActivationBindingProviderV1(
                state=state,
                load_enabled=lambda: load_current_figma_configuration_v1(
                    current, store=store, tenant_id="tenant-personal-qualification"
                ),
                load_lifecycle=lambda a: store.load(
                    connector_installation_id=a.connector_installation_id,
                    installation_generation=a.installation_generation,
                ),
                resolve_credential=lambda _: SecretStr("synthetic-token"),
                objects=objects,
                reader=objects,
                broker=broker,
                owner_id="quota-native",
                now=lambda: datetime.now(UTC),
            )

        gated = supervisor_type(quota_provider())
        assert gated.process_once() == 1
        assert (
            store.load(
                connector_installation_id=current.connector_installation_id,
                installation_generation=1,
            ).snapshot.state
            is SourceConnectionStateV1.ACTION_REQUIRED
        )
        before = len(opener.requests)
        assert supervisor_type(quota_provider()).process_once() == 0
        assert len(opener.requests) == before and not broker.messages
        active = FigmaAuthorityV1.model_validate_json(current.artifact_paths()[2].read_bytes())
        resource = state.registered_resources(active.acquisition_installation())[0]
        assert state.cursor(active.acquisition_installation(), resource).cursor_version == 0
        app = compose_machine_source_onboarding_runtime_v1(
            current,
            tenant_id="tenant-personal-qualification",
            origin="https://localhost:8790",
            store=store,
            patch_secret=lambda **_: pytest.fail("quota does not rewrite credentials"),
        )
        page = app.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf").body
        assert b"If API quota caused this fence" in page and b"Retry-After" in page
        assert len(opener.requests) == before
