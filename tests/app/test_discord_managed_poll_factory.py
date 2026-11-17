"""Managed Discord must own one supervised Gateway lifecycle, not REST-only LIVE polling."""

from datetime import timedelta

from fyralis.app.source_onboarding_runtime import SourceOnboardingRuntimeConfigV1
from fyralis.foundation import SystemClock
from tests.app.test_source_onboarding_discord_runtime import ORIGIN, _config
from tests.app.test_source_poll_runtime_environment import _role_environment


def test_root_composes_source_owned_gateway_provider_and_closes_it_before_custody(
    tmp_path, monkeypatch
):
    from fyralis.app import source_poll_runtime_environment as root

    source = _config(tmp_path, "http://127.0.0.1:1")
    configuration = SourceOnboardingRuntimeConfigV1(
        tenant_id="tenant-atlas", origin=ORIGIN, discord=source
    )
    events, observed = [], {}

    class Dependency:
        def __init__(self, *args, **kwargs):
            pass

        def close(self):
            events.append("custody_close")

    class Provider:
        def __init__(self, **kwargs):
            observed.update(kwargs)

        def __call__(self):
            events.append("source_polled")
            return ()

        def close(self):
            events.append("source_closed")

    class Supervisor:
        def __init__(self, provider, **kwargs):
            self.provider = provider

        def process_once(self):
            self.provider()
            return 0

    for name in (
        "PostgresSourceConnectionStoreV1",
        "PostgresAcquisitionState",
        "S3RawObjectStore",
        "KafkaConfirmedPublisher",
    ):
        monkeypatch.setattr(root, name, Dependency)
    monkeypatch.setattr(root, "load_source_onboarding_runtime_config_v1", lambda _: configuration)
    monkeypatch.setattr(root, "DiscordManagedGatewayBindingProviderV1", Provider, raising=False)
    monkeypatch.setattr(root, "SourceActivationSupervisorV1", Supervisor)
    process = root.compose_environment_source_poll_role_process(
        {
            **_role_environment(enabled=True),
            "FYRALIS_SOURCE_ONBOARDING_CONFIG": "/unused.json",
            "FYRALIS_DATABASE_URL": "unused",
            "FYRALIS_ACQUISITION_OWNER_ID": "proof",
            "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "unused:9093",
            "FYRALIS_RAW_S3_BUCKET": "unused",
            "FYRALIS_RAW_S3_REGION": "us-east-1",
            "FYRALIS_RAW_S3_RETENTION_CLASS": "raw-30d",
        },
        clock=SystemClock(),
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )
    assert "resolve_token" in observed, "root still composes REST-only Discord acquisition"
    assert observed["objects"] is observed["reader"]
    assert observed["backfill_end"] - observed["backfill_start"] == timedelta(days=90)
    assert observed["api_base_url"] == source.api_base_url
    assert observed["limits"] == source.http_limits
    assert callable(observed["connect"]) and callable(observed["confirm_projection"])
    assert events == []  # Construction neither polls nor opens a provider session.
    assert process.runtime is not None and process.runtime.process_one() is None
    assert events == ["source_polled"]
    process.close()
    assert events[1:] == ["source_closed", "custody_close", "custody_close"]
