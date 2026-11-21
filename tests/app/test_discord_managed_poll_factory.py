"""Managed Discord must own one supervised Gateway lifecycle, not REST-only LIVE polling."""

from datetime import timedelta

import pytest

from fyralis.app.discord_sourceauthority import CurrentDiscordSelectionV1
from fyralis.app.source_onboarding_runtime import SourceOnboardingRuntimeConfigV1
from fyralis.foundation import FrozenClock
from tests.app.test_source_onboarding_discord_runtime import ENGINEERING, ORIGIN, _config
from tests.app.test_source_poll_runtime_environment import _role_environment
from tests.connectors.test_chat_native_transport import NOW


@pytest.mark.parametrize(
    "activation_delay",
    [timedelta(0), timedelta(hours=1)],
    ids=["active-at-start", "delayed-human-activation-window"],
)
def test_root_composes_source_owned_gateway_provider_and_closes_it_before_custody(
    tmp_path, monkeypatch, activation_delay
):
    from fyralis.app import source_poll_runtime_environment as root

    source = _config(tmp_path, "http://127.0.0.1:1")
    configuration = SourceOnboardingRuntimeConfigV1(
        tenant_id="tenant-atlas", origin=ORIGIN, discord=source
    )
    events, observed = [], {}
    clock = FrozenClock(NOW)
    selected = CurrentDiscordSelectionV1(
        source.authority.model_copy(update={"enabled": True}), (ENGINEERING,)
    )
    current = [None if activation_delay else selected]

    class Dependency:
        def __init__(self, *args, **kwargs):
            pass

        def close(self):
            events.append("custody_close")

    class Provider:
        def __init__(self, **kwargs):
            observed.update(kwargs)

        def __call__(self):
            if observed["load_current"]() is None:
                return ()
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
    monkeypatch.setattr(root, "load_current_discord_selection_v1", lambda *a, **k: current[0])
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
        clock=clock,
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )
    assert events == []  # Composition neither polls nor opens a provider session.
    assert process.runtime is not None
    if activation_delay:
        assert process.runtime.process_one() is None
        assert not events
        assert not observed, "inactive Discord froze its backfill window at service composition"
        clock._instant += activation_delay
        current[0] = selected
    assert process.runtime.process_one() is None
    assert "resolve_token" in observed, "root still composes REST-only Discord acquisition"
    assert observed["objects"] is observed["reader"]
    assert observed["backfill_end"] - observed["backfill_start"] == timedelta(days=90)
    assert observed["backfill_end"] == clock.now()
    assert observed["api_base_url"] == source.api_base_url
    assert observed["limits"] == source.http_limits
    assert callable(observed["connect"]) and callable(observed["confirm_projection"])
    assert events == ["source_polled"]
    process.close()
    assert events[1:] == ["source_closed", "custody_close", "custody_close"]
