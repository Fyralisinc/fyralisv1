"""Managed chat roots register V2 owners cold and reload current authority on use."""

from types import SimpleNamespace

import pytest

from fyralis.app import source_evidence_runtime_environment as evidence_runtime
from fyralis.app import source_raw_normalizer_runtime_environment as raw_runtime
from fyralis.app.commands import RuntimeRole
from fyralis.app.settings import load_role_settings
from fyralis.app.source_onboarding_runtime import SourceOnboardingRuntimeConfigV1
from fyralis.app.worker import RoleProcess
from fyralis.connectors.discord import DISCORD_API_BASE
from fyralis.foundation import SystemClock
from fyralis.ingestion import AuthorityAssertionV1
from tests.app.test_source_evidence_runtime_environment import _environment
from tests.app.test_source_onboarding_discord_runtime import _config as discord_config
from tests.app.test_source_onboarding_telegram_runtime import _config as telegram_config


@pytest.mark.parametrize("source", ["discord", "telegram"])
def test_chat_cold_factories_use_managed_versions_and_live_current_callbacks(
    source, tmp_path, monkeypatch
):
    configuration = (
        discord_config(tmp_path, DISCORD_API_BASE)
        if source == "discord"
        else telegram_config(tmp_path)
    )
    tenant = configuration.authority.tenant_id if source == "discord" else "tenant-acme"
    runtime = SourceOnboardingRuntimeConfigV1(
        tenant_id=tenant, origin="https://localhost:8790", **{source: configuration}
    )
    observed, reads = {}, []

    def inactive(*args, **kwargs):
        reads.append(source)
        return None

    for module in (raw_runtime, evidence_runtime):
        monkeypatch.setattr(module, "load_source_onboarding_runtime_config_v1", lambda _: runtime)
        monkeypatch.setattr(module, "load_current_discord_selection_v1", inactive)
        monkeypatch.setattr(module, "load_current_telegram_configuration_v2", inactive)
    monkeypatch.setattr(
        evidence_runtime, "load_current_telegram_native_chat_authority_v2", inactive
    )

    def compose_evidence(environment, **values):
        observed["evidence"] = values
        return RoleProcess(
            settings=load_role_settings(RuntimeRole.EVIDENCE_COORDINATOR, environment)
        )

    def compose_raw(environment, **values):
        observed["raw"] = values
        return RoleProcess(settings=load_role_settings(RuntimeRole.RAW_NORMALIZER, environment))

    monkeypatch.setattr(
        evidence_runtime, "compose_concrete_evidence_coordinator_role_process", compose_evidence
    )
    monkeypatch.setattr(raw_runtime, "compose_concrete_raw_normalizer_role_process", compose_raw)
    environment = {
        **_environment(),
        "FYRALIS_SOURCE_ONBOARDING_CONFIG": "/unused/config.json",
        "FYRALIS_DATABASE_URL": "postgresql://unused/database",
        "FYRALIS_AUTHORITY_DATABASE_URL": "postgresql://unused/authority",
        "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "unused:9093",
        "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL": "SSL",
        "FYRALIS_KAFKA_CLUSTER_ID": "chat-factory",
        "FYRALIS_RAW_S3_BUCKET": "synthetic-raw",
        "FYRALIS_RAW_S3_REGION": "us-east-1",
        "FYRALIS_RAW_S3_RETENTION_CLASS": "raw-30d",
    }
    evidence_runtime.compose_environment_native_evidence_role_process(
        environment,
        clock=SystemClock(),
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )
    raw_runtime.compose_environment_source_raw_normalizer_role_process(
        {**environment, "FYRALIS_ROLE": RuntimeRole.RAW_NORMALIZER.value},
        now=SystemClock().now,
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )
    assert reads == []  # Composition never discovers content or starts a Telegram session.
    capabilities = observed["evidence"]["capabilities"]
    assert capabilities.sources == (source,)
    registration = capabilities.evidence_capabilities().resolve(source)
    assert registration.accepted_normalizer_version == f"{source}-native-v2"
    assertion = AuthorityAssertionV1(
        tenant_id=tenant,
        source_instance_id=f"{source}:acme",
        connector_installation_id=f"{source}-acme",
        installation_generation=1,
        source_type=source,
    )
    for _ in range(2):
        with pytest.raises(PermissionError, match="unavailable or stale"):
            registration.authority_loader(assertion)
    assert reads == [source, source]
    assert registration.authority_observer is not None
    raw_capabilities = observed["raw"]["capabilities"]
    assert raw_capabilities.sources == (source,)
    normalizer = next(item for item in raw_capabilities.registrations if item.source == source)
    assert normalizer.ingress_kinds == frozenset(
        {"discord_rest" if source == "discord" else "telegram_process"}
    )
    with pytest.raises((ValueError, PermissionError), match=r"unavailable|current|authority"):
        normalizer.normalizer(None, b"{}", SimpleNamespace())
    assert reads == [source, source, source]
