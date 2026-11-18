"""Value-free Gateway failure evidence survives a background lifecycle fence."""

from datetime import timedelta
from types import SimpleNamespace

import pytest

from fyralis.app.discord_gateway_runtime import DiscordGatewayManagedLoopV1
from fyralis.app.source_activation_discord_gateway import DiscordManagedGatewayBindingProviderV1
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.connectors.http import (
    SourceAuthenticationError,
    SourceHttpLimitsV1,
    SourceHttpUnavailable,
)
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from tests.app.test_discord_gateway_core import ready, setup
from tests.connectors.test_chat_native_transport import NOW

POISON = "private-token-session-provider-value-NEVER"


def provider_for(selection, state=SourceConnectionStateV1.ACTIVE):
    lifecycle = SimpleNamespace(snapshot=SimpleNamespace(state=state), actions=0)

    def fence(**kwargs):
        lifecycle.actions += 1
        lifecycle.snapshot.state = SourceConnectionStateV1.ACTION_REQUIRED

    lifecycle.require_action = fence

    def current():
        return (
            selection
            if lifecycle.snapshot.state
            in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
            else None
        )

    def forbidden(*args, **kwargs):
        raise AssertionError("No provider/resource operation is authorized")

    objects = InMemoryRawObjectStore()
    provider = DiscordManagedGatewayBindingProviderV1(
        state=SimpleNamespace(),
        connect=forbidden,
        load_current=current,
        load_lifecycle=lambda _: lifecycle,
        resolve_token=forbidden,
        confirm_projection=forbidden,
        new_client=forbidden,
        credential_reference="secret://fixture/discord",
        objects=objects,
        reader=objects,
        broker=InMemoryRawBroker(),
        backfill_start=NOW - timedelta(days=1),
        backfill_end=NOW,
        owner_id="diagnostic-only",
        limits=SourceHttpLimitsV1(),
        now=lambda: NOW,
        dial=forbidden,
    )
    return provider, lifecycle


def rejected_ready():
    core, *_, current = setup()
    with pytest.raises(SourceAuthenticationError) as caught:
        core._ready(
            ready(
                _trace=[POISON],
                **{POISON: POISON},
                session_id=POISON,
                application={"id": "999", "flags": 1 << 19},
            )["d"]
        )
    return core, current[0], caught.value


def test_wrong_ready_identity_has_closed_reason_without_values_or_unknown_names():
    _, _, error = rejected_ready()
    assert str(error) == "Gateway READY differs from reviewed application, bot or guild"
    assert not hasattr(error, "unexpected_field_count")
    assert POISON not in str(error)
    assert not hasattr(error, "payload")


def test_actual_background_failure_is_logged_before_fence_and_survives_close(caplog):
    core, selection, error = rejected_ready()
    provider, lifecycle = provider_for(selection)

    def start(**kwargs):
        raise error

    runtime = SimpleNamespace(
        core=core,
        installation=SimpleNamespace(max_concurrent_leases=2),
        start=start,
        close=lambda **kwargs: None,
    )
    loop = DiscordGatewayManagedLoopV1(
        runtime=runtime,
        dial=lambda _: None,
        now=lambda: NOW,
        on_failure=lambda failure: provider._notify_failure(selection, failure),
    )
    provider.loop = loop
    with caplog.at_level("ERROR"):
        loop.start()
        loop._thread.join(2)
        assert not loop.running and loop.failure is error
        assert lifecycle.actions == 1
        provider.close()
    assert provider.loop is None
    assert "READY_IDENTITY" in caplog.text and "identifying" in caplog.text
    assert "unexpected_fields" not in caplog.text and "trace_present" not in caplog.text
    assert POISON not in caplog.text
    assert "synthetic-gateway-token" not in caplog.text


@pytest.mark.parametrize("mode", ["retryable", "stale", "stopped"])
def test_noncurrent_or_retryable_failures_remain_quiet(mode, caplog):
    core, *_, current = setup()
    state = SourceConnectionStateV1.PAUSED if mode == "stale" else SourceConnectionStateV1.ACTIVE
    provider, lifecycle = provider_for(current[0], state)
    provider.loop = SimpleNamespace(runtime=SimpleNamespace(core=core))
    error = (
        SourceHttpUnavailable(POISON) if mode == "retryable" else SourceAuthenticationError(POISON)
    )
    if mode == "stopped":
        provider.load_current = lambda: None
    with caplog.at_level("ERROR"):
        provider._notify_failure(current[0], error)
    assert not caplog.records and lifecycle.actions == 0


@pytest.mark.parametrize(
    "kind,message,expected",
    [
        ("auth", "Gateway READY differs from reviewed application, bot or guild", "READY_IDENTITY"),
        ("auth", "Gateway READY lacks reviewed privileged intent access", "READY_INTENTS"),
        ("protocol", "Gateway READY session identity is malformed", "READY_SESSION"),
        ("transport", "Gateway TLS verification failed", "TRANSPORT_TLS"),
        ("auth", POISON, "OTHER"),
        ("unknown", POISON, "OTHER"),
    ],
)
def test_only_fixed_codes_survive_poisoned_exception_messages_and_phase(
    kind, message, expected, caplog
):
    from fyralis.app.discord_gateway_core import DiscordGatewayProtocolError
    from fyralis.app.discord_gateway_transport import DiscordGatewayTransportError

    _core, *_, current = setup()
    provider, lifecycle = provider_for(current[0])
    provider.loop = SimpleNamespace(runtime=SimpleNamespace(core=SimpleNamespace(phase=POISON)))
    error = {
        "auth": SourceAuthenticationError,
        "protocol": DiscordGatewayProtocolError,
        "transport": DiscordGatewayTransportError,
        "unknown": RuntimeError,
    }[kind](message)
    with caplog.at_level("ERROR"):
        provider._notify_failure(current[0], error)
    assert lifecycle.actions == 1 and len(caplog.records) == 1
    assert f"code={expected}" in caplog.text and "phase=OTHER" in caplog.text
    assert POISON not in caplog.text
    assert not caplog.records[0].exc_info


@pytest.mark.parametrize("kind", ["MALFORMED", "VALIDATION"])
def test_existing_malformed_and_validation_classes_log_no_input_details(kind, caplog):
    from pydantic import ValidationError

    from fyralis.connectors.http import SourceMalformedResponse

    _core, *_, current = setup()
    provider, lifecycle = provider_for(current[0])
    provider.loop = SimpleNamespace(
        runtime=SimpleNamespace(core=SimpleNamespace(phase="identifying"))
    )
    error = (
        SourceMalformedResponse(POISON)
        if kind == "MALFORMED"
        else ValidationError.from_exception_data(
            POISON, [{"type": "string_type", "loc": (POISON,), "input": POISON}]
        )
    )
    with caplog.at_level("ERROR"):
        provider._notify_failure(current[0], error)
    assert lifecycle.actions == 1 and len(caplog.records) == 1
    assert f"class={kind}" in caplog.text and "code=OTHER" in caplog.text
    assert POISON not in caplog.text
