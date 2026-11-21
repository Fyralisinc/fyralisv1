"""Poll composition app-authentication ports only; no acquisition or provider calls."""

from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from fyralis.app import source_poll_runtime_environment as runtime
from fyralis.app.jira_publisher_app import JiraPublisherAppCredentialsV1
from fyralis.app.slack_app_credentials import SlackAppCredentialsV1
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1, SourceSecretReferenceV1
from fyralis.app.source_onboarding_runtime import SourceOnboardingRuntimeConfigV1
from fyralis.foundation import SystemClock
from tests.app.test_source_onboarding_runtime import _config
from tests.app.test_source_onboarding_slack_notion_runtime import configuration
from tests.app.test_source_poll_runtime_environment import _role_environment


class ManagerBoundaryReached(Exception):
    """Stop before activation provider construction or any acquisition work."""


@pytest.mark.parametrize("source", ["slack", "jira"])
def test_current_generation_app_pair_reaches_refresh_manager_without_legacy_environment(
    tmp_path, monkeypatch, source
):
    tenant, origin, generation = "tenant-acme", "https://fyralis.example", 4
    app_config = dict(
        secret_target=dict(
            namespace="fyralis", secret_name=source + "-app", secret_key="credential"
        ),
        secret_mount_root=str(tmp_path / (source + "-app")),
        state_directory=str(tmp_path / (source + "-app-state")),
    )
    if source == "jira":
        raw = _config(tmp_path)
        raw["jira"]["publisher_app"] = app_config
        raw["jira"].pop("oauth_client_id")
        raw["jira"].pop("oauth_client_secret_reference")
        connector = raw["jira"]["connector_installation_id"]
        secret_name = "jira-source"
        app = JiraPublisherAppCredentialsV1(
            tenant_id=tenant,
            connector_installation_id=connector,
            installation_generation=generation,
            redirect_uri=origin + "/oauth/jira/callback",
            client_id="saved-publisher-client",
            client_secret=SecretStr("saved-publisher-secret"),
        )
    else:
        slack = configuration(tmp_path).model_dump(mode="json")
        slack["slack_app"] = app_config
        raw = dict(tenant_id=tenant, origin=origin, slack_notion=slack)
        connector = "trial-slack-T-ACME"
        secret_name = "slack-token"
        app = SlackAppCredentialsV1(
            tenant_id=tenant,
            connector_installation_id=connector,
            installation_generation=generation,
            redirect_uri=origin + "/oauth/slack/callback",
            client_id="123.456",
            client_secret=SecretStr("saved-slack-secret"),
            signing_secret=SecretStr("saved-signing-secret"),
        )
    import json

    config = SourceOnboardingRuntimeConfigV1.model_validate_json(json.dumps(raw), strict=True)
    reference = SourceSecretReferenceV1(
        secret_id=f"secret://kubernetes/fyralis/{secret_name}/credential"
    )
    observed = {}

    class Dependency:
        def __init__(self, *args, **kwargs):
            pass

        def close(self):
            pass

        def resolve(self, *_):
            pytest.fail("token/provider access is outside composition gate")

    class Store(Dependency):
        def latest_generation(self, **_):
            return generation

        def credential_version_store(self, **_):
            return Dependency()

        def oauth_state_store(self, **_):
            return Dependency()

        def load(self, **_):
            return SimpleNamespace(
                snapshot=SimpleNamespace(
                    state=SourceConnectionStateV1.ACTIVE, secret_reference=reference
                )
            )

    store = Store()

    class AppStore:
        def __init__(self, configuration, **kwargs):
            observed["configuration"] = configuration
            observed["arguments"] = kwargs

        def load(self):
            observed["loads"] = observed.get("loads", 0) + 1
            return app

    def manager(**kwargs):
        oauth = kwargs["oauth"]
        callback = oauth._slack_app if source == "slack" else oauth._app_credentials
        assert callback is not None, "managed app callback is absent from OAuth consumer"
        assert callback() == app
        if source == "slack":
            assert oauth._slack_client() == ("123.456", "saved-slack-secret")
        assert kwargs["installation_generation"] == generation
        assert kwargs["connector_installation_id"] == connector
        observed["manager"] = True
        raise ManagerBoundaryReached

    class Supervisor:
        def __init__(self, provider, **_):
            self.provider = provider

        def process_once(self):
            self.provider()
            return 0

    for name in (
        "PostgresAcquisitionState",
        "S3RawObjectStore",
        "KafkaConfirmedPublisher",
        "MountedKubernetesSourceCredentialResolverV1",
        "VersionedSourceCredentialResolverV1",
        "VersionedSourceCredentialStoreV1",
        "KubernetesSourceCredentialStoreV1",
        "InClusterKubernetesSecretPatchV1",
    ):
        monkeypatch.setattr(runtime, name, Dependency)
    monkeypatch.setattr(runtime, "PostgresSourceConnectionStoreV1", lambda *a, **k: store)
    monkeypatch.setattr(runtime, "load_source_onboarding_runtime_config_v1", lambda _: config)
    monkeypatch.setattr(runtime, "SlackAppCredentialStoreV1", AppStore, raising=False)
    monkeypatch.setattr(runtime, "JiraPublisherAppStoreV1", AppStore, raising=False)
    monkeypatch.setattr(runtime, "SourceOAuthCredentialManagerV1", manager)
    monkeypatch.setattr(runtime, "JiraOAuthCredentialManagerV1", manager)
    monkeypatch.setattr(runtime, "SourceActivationSupervisorV1", Supervisor)
    monkeypatch.setattr(
        runtime,
        "load_current_slack_configuration_v1",
        lambda *a, **k: SimpleNamespace(
            connector_installation_id=connector, installation_generation=generation
        ),
    )
    monkeypatch.setattr(
        runtime,
        "compose_ingestion_role_process",
        lambda *a, **k: SimpleNamespace(process_one=k["process_one"]),
    )
    env = {
        **_role_environment(enabled=True),
        "FYRALIS_SOURCE_ONBOARDING_CONFIG": "/config.json",
        "FYRALIS_DATABASE_URL": "unused",
        "FYRALIS_ACQUISITION_OWNER_ID": "proof",
        "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "unused:9093",
        "FYRALIS_RAW_S3_BUCKET": "unused",
        "FYRALIS_RAW_S3_REGION": "us-east-1",
        "FYRALIS_RAW_S3_RETENTION_CLASS": "raw-30d",
    }
    with pytest.raises(ManagerBoundaryReached):
        process = runtime.compose_environment_source_poll_role_process(
            env,
            clock=SystemClock(),
            shutdown_requested=lambda: True,
            idle_wait=lambda: None,
            readiness=lambda: True,
        )
        process.process_one()
    args = observed["arguments"]
    assert args["tenant_id"] == tenant and args["connector_installation_id"] == connector
    assert args["installation_generation"] == generation and args["origin"] == origin
    assert args["store"] is store and observed["manager"]
    assert observed["configuration"].secret_target.secret_name == source + "-app"
    # A poll-side loader must never gain the onboarding app-credential writer.
    patch = args.get("patch_secret")
    if patch is not None:
        with pytest.raises((PermissionError, RuntimeError)):
            patch(target=object(), merge_patch=b"{}")
