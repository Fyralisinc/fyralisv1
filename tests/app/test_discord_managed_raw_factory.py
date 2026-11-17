"""The actual raw composition must bind each qualified Discord ingress and its reader."""

from types import SimpleNamespace

import pytest

from fyralis.app.commands import RuntimeRole
from fyralis.app.settings import load_role_settings
from fyralis.app.source_onboarding_runtime import SourceOnboardingRuntimeConfigV1
from fyralis.app.worker import RoleProcess
from tests.app.test_source_onboarding_discord_runtime import ORIGIN, _config
from tests.app.test_source_raw_normalizer_runtime_environment import _environment


def test_managed_discord_factory_dispatches_three_ingresses_with_one_bound_reader(
    tmp_path, monkeypatch
):
    from fyralis.app import source_raw_normalizer_runtime_environment as root

    configuration = SourceOnboardingRuntimeConfigV1(
        tenant_id="tenant-atlas", origin=ORIGIN, discord=_config(tmp_path, "http://127.0.0.1:1")
    )
    monkeypatch.setattr(root, "load_source_onboarding_runtime_config_v1", lambda _: configuration)
    observed = {}
    constructed = {}

    def normalizer(kind):
        def build(**kwargs):
            constructed[kind] = kwargs

            def decode(message, raw, delivery):
                assert raw == b"original sealed body" and delivery is witness
                if kind == "discord_hydration":
                    assert kwargs["reader"].read("original-trigger") == b"original trigger"
                return (kind,)

            return decode

        return build

    for name, kind in (
        ("PersistedDiscordRestRawNormalizerV1", "discord_rest"),
        ("PersistedDiscordGatewayRawNormalizerV1", "discord_gateway"),
        ("PersistedDiscordHydrationRawNormalizerV1", "discord_hydration"),
    ):
        monkeypatch.setattr(root, name, normalizer(kind), raising=False)

    def compose(environment, **kwargs):
        observed.update(kwargs)
        return RoleProcess(settings=load_role_settings(RuntimeRole.RAW_NORMALIZER, environment))

    monkeypatch.setattr(root, "compose_concrete_raw_normalizer_role_process", compose)
    root.compose_environment_source_raw_normalizer_role_process(
        {
            **_environment(enabled=True),
            "FYRALIS_SOURCE_ONBOARDING_CONFIG": str(tmp_path / "unused.json"),
            "FYRALIS_DATABASE_URL": "postgresql://unused/fyralis",
            "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "kafka.internal:9093",
            "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL": "SSL",
            "FYRALIS_RAW_S3_BUCKET": "fyralis-raw",
            "FYRALIS_RAW_S3_REGION": "us-east-1",
            "FYRALIS_RAW_S3_RETENTION_CLASS": "raw-30d",
        },
        now=lambda: pytest.fail("composition started capture"),
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )
    (registration,) = observed["capabilities"].registrations
    kinds = {"discord_rest", "discord_gateway", "discord_hydration"}
    assert registration.ingress_kinds == kinds
    witness = object()

    class Reader:
        def read(self, key):
            assert key == "original-trigger"
            return b"original trigger"

    observed["bind_raw_object_reader"](Reader())
    for kind in kinds:
        assert registration.normalizer(
            SimpleNamespace(ingress_kind=kind), b"original sealed body", witness
        ) == (kind,)
    assert constructed["discord_rest"]["maximum_concurrent_leases"] == 2
    assert constructed["discord_gateway"]["maximum_concurrent_leases"] == 2
    with pytest.raises(ValueError, match="Discord ingress"):
        registration.normalizer(SimpleNamespace(ingress_kind="other"), b"", witness)
