"""REST empty-page controls must retain metadata completion beside Gateway mutations."""

import json

from fyralis.app.source_onboarding_runtime import SourceOnboardingRuntimeConfigV1
from fyralis.app.worker import RoleProcess
from fyralis.connectors.discord.normalization import DiscordNativeControlV1
from tests.app.test_source_evidence_runtime_environment import _compose, _environment
from tests.app.test_source_onboarding_discord_runtime import ENGINEERING, ORIGIN, _config


def test_discord_root_keeps_rest_metadata_out_of_gateway_lifecycle_handler(tmp_path, monkeypatch):
    from fyralis.app import source_evidence_runtime_environment as root

    configuration = SourceOnboardingRuntimeConfigV1(
        tenant_id="tenant-atlas", origin=ORIGIN, discord=_config(tmp_path, "http://127.0.0.1:1")
    )
    monkeypatch.setattr(root, "load_source_onboarding_runtime_config_v1", lambda _: configuration)
    observed, handled = {}, []

    class Handler:
        def __init__(self, **kwargs):
            observed["gateway_handler_arguments"] = kwargs

        def __call__(self, payload):
            assert json.loads(payload)["schema_version"] == "discord-managed-gateway-control-v2"
            handled.append(payload)

    def compose(environment, **kwargs):
        from fyralis.app.commands import RuntimeRole
        from fyralis.app.settings import load_role_settings

        observed.update(kwargs)
        return RoleProcess(
            settings=load_role_settings(RuntimeRole.EVIDENCE_COORDINATOR, environment)
        )

    monkeypatch.setattr(root, "DiscordGatewayLifecycleControlHandlerV2", Handler)
    monkeypatch.setattr(root, "compose_concrete_evidence_coordinator_role_process", compose)
    _compose(
        {
            **_environment(),
            "FYRALIS_SOURCE_ONBOARDING_CONFIG": str(tmp_path / "unused.json"),
            "FYRALIS_DATABASE_URL": "postgresql://unused/fyralis",
            "FYRALIS_AUTHORITY_DATABASE_URL": "postgresql://unused-authority/fyralis",
            "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "kafka.internal:9093",
            "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL": "SSL",
            "FYRALIS_KAFKA_CLUSTER_ID": "discord-qualified-cluster",
        }
    )
    empty = (
        DiscordNativeControlV1(
            authority_digest="a" * 64,
            raw_digest="b" * 64,
            resource_kind="channel_messages",
            resource_id=ENGINEERING,
        )
        .model_dump_json()
        .encode()
    )
    observed["control_handlers"]["discord"](empty)
    assert handled == []
    assert callable(observed["gateway_handler_arguments"]["retire_control"])
    # The real Gateway handler owns exact V2 validation/custody; this spy proves dispatch only.
    gateway = b'{"schema_version":"discord-managed-gateway-control-v2"}'
    observed["control_handlers"]["discord"](gateway)
    assert handled == [gateway]
