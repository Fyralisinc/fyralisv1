"""The actual raw composition must bind each qualified Discord ingress and its reader."""

import hashlib
from types import SimpleNamespace

import pytest

from fyralis.app.commands import RuntimeRole
from fyralis.app.raw_normalizer import RawNormalizerWorker
from fyralis.app.settings import load_role_settings
from fyralis.app.source_onboarding_runtime import SourceOnboardingRuntimeConfigV1
from fyralis.app.worker import RoleProcess
from fyralis.connectors.http import SourceHttpUnavailable
from fyralis.connectors.runtime import (
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    NormalizationDlqReasonV1,
    NormalizationRejected,
    RawCaptureCommandV1,
    RawDeliveryV1,
    capture_raw_page_v1,
    deserialize_normalization_dlq_v1,
)
from fyralis.connectors.runtime.kafka import KafkaTransportUnavailable
from tests.app.test_jira_v3_ingestion_capability import _RawConsumer
from tests.app.test_source_onboarding_discord_runtime import ORIGIN, _config
from tests.app.test_source_raw_normalizer_runtime_environment import _environment


@pytest.mark.parametrize(
    ("decoder_failure", "selected_ingress"),
    [pytest.param(None, None, id="dispatch")]
    + [
        pytest.param(failure, ingress, id=f"{label}-{ingress}")
        for failure, label in (
            (PermissionError, "authority-rejection-original-wire-dlq"),
            (SourceHttpUnavailable, "pending-hold"),
            (KafkaTransportUnavailable, "transport-fault"),
        )
        for ingress in ("discord_rest", "discord_gateway", "discord_hydration")
    ],
)
def test_managed_discord_factory_dispatches_three_ingresses_with_one_bound_reader(
    tmp_path, monkeypatch, decoder_failure, selected_ingress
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
                if decoder_failure is not None:
                    raise decoder_failure("synthetic scoped decoder failure")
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
    for kind in [selected_ingress] if selected_ingress else sorted(kinds):
        if decoder_failure is None:
            assert registration.normalizer(
                SimpleNamespace(ingress_kind=kind), b"original sealed body", witness
            ) == (kind,)
            continue
        objects, raw_broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        raw = b"original sealed body"
        custody = capture_raw_page_v1(
            RawCaptureCommandV1(
                tenant_id="tenant-atlas",
                source_instance_id="discord:test",
                connector_installation_id="discord:test",
                installation_generation=1,
                capture_id="0123456789abcdef0123456789abcdef",
                ingress_kind=kind,
                stream_name="fyralis.v1.raw.discord",
            ),
            SimpleNamespace(
                installation_generation=1,
                raw_response=raw,
                raw_digest=hashlib.sha256(raw).hexdigest(),
            ),
            objects=objects,
            broker=raw_broker,
        )
        witness = RawDeliveryV1(
            stream_name=custody.stream_name, partition=0, offset=0, message=raw_broker.messages[0]
        )
        consumer, broker = _RawConsumer(witness), InMemoryNormalizationBroker()
        worker = RawNormalizerWorker(
            consumer=consumer,
            objects=objects,
            broker=broker,
            registry=observed["capabilities"].raw_normalizers(),
        )
        if decoder_failure is PermissionError:
            with pytest.raises(NormalizationRejected) as caught:
                registration.normalizer(SimpleNamespace(ingress_kind=kind), raw, witness)
            assert caught.value.reason is NormalizationDlqReasonV1.NORMALIZATION_REJECTED
            receipt = worker.process_one()
            assert receipt is not None and receipt.outcome == "dlq"
            assert len(consumer.commits) == 1 and len(broker.messages) == 1
            output = broker.messages[0]
            assert output.stream_name == "fyralis.v1.dlq.discord"
            parked = deserialize_normalization_dlq_v1(output.payload)
            assert parked.reason is NormalizationDlqReasonV1.NORMALIZATION_REJECTED
            assert parked.raw_message_digest == hashlib.sha256(witness.message).hexdigest()
            assert parked.object_key == custody.object_receipt.object_key
            assert objects.read(parked.object_key) == raw
        else:
            with pytest.raises(decoder_failure, match="synthetic scoped decoder failure"):
                worker.process_one()
            assert not consumer.commits and not broker.messages
    assert constructed["discord_rest"]["maximum_concurrent_leases"] == 2
    assert constructed["discord_gateway"]["maximum_concurrent_leases"] == 2
    with pytest.raises(ValueError, match="Discord ingress"):
        registration.normalizer(SimpleNamespace(ingress_kind="other"), b"", witness)
