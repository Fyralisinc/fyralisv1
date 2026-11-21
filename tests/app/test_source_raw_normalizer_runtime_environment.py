from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from fyralis.app.commands import RuntimeRole
from fyralis.app.settings import load_role_settings
from fyralis.app.source_raw_normalizer_runtime_environment import (
    compose_environment_source_raw_normalizer_role_process,
)
from fyralis.app.worker import RoleProcess
from tests.app.test_source_onboarding_runtime import _config


def _environment(*, enabled: bool) -> dict[str, str]:
    return {
        "FYRALIS_ROLE": RuntimeRole.RAW_NORMALIZER.value,
        "FYRALIS_RELEASE_VERSION": "0.1.0",
        "FYRALIS_ROLE_ENABLED": "true" if enabled else "false",
        "FYRALIS_SOURCE_INTAKE_ENABLED": "false",
        "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
        "FYRALIS_THINK_ENABLED": "false",
        "FYRALIS_DATABASE_CONNECTIONS_PER_POD": "1",
    }


def test_disabled_role_requires_no_runtime_configuration() -> None:
    process = compose_environment_source_raw_normalizer_role_process(
        _environment(enabled=False),
        now=lambda: pytest.fail("disabled role read the clock"),
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )

    assert process.runtime is None


def test_enabled_role_registers_configured_source_and_durable_dependencies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fyralis.app import source_raw_normalizer_runtime_environment as runtime

    config_path = tmp_path / "source-onboarding.json"
    config_path.write_text(json.dumps(_config(tmp_path)))
    observed: dict[str, Any] = {}

    def compose(environment: dict[str, str], **values: Any) -> RoleProcess:
        observed.update(values)
        return RoleProcess(
            settings=load_role_settings(RuntimeRole.RAW_NORMALIZER, environment)
        )

    monkeypatch.setattr(runtime, "compose_concrete_raw_normalizer_role_process", compose)
    environment = {
        **_environment(enabled=True),
        "FYRALIS_SOURCE_ONBOARDING_CONFIG": str(config_path),
        "FYRALIS_DATABASE_URL": "postgresql://db/fyralis",
        "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "kafka.internal:9093",
        "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL": "SSL",
        "FYRALIS_RAW_S3_BUCKET": "fyralis-raw",
        "FYRALIS_RAW_S3_REGION": "us-east-1",
        "FYRALIS_RAW_S3_RETENTION_CLASS": "raw-30d",
    }

    compose_environment_source_raw_normalizer_role_process(
        environment,
        now=lambda: pytest.fail("composition read the clock"),
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )

    assert observed["capabilities"].sources == ("jira",)
    assert observed["configuration"].consumer_group_id == (
        "fyralis-source-normalizer-v1"
    )
    assert observed["configuration"].normalized_publisher_kafka.client_id == (
        "fyralis-source-normalizer-v1"
    )


def test_enabled_role_registers_grafana_poll_and_webhook_normalizer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fyralis.app import source_raw_normalizer_runtime_environment as runtime

    config_path = tmp_path / "source-onboarding.json"
    config_path.write_text(
        json.dumps(
            {
                "tenant_id": "tenant-acme",
                "origin": "https://fyralis.example",
                "machine_sources": [
                    {
                        "source_key": "grafana",
                        "source_instance_id": "grafana:acme",
                        "connector_installation_id": "grafana-acme",
                        "installation_generation": 1,
                        "canary_item_limit": 10,
                        "secret_namespace": "fyralis",
                        "secret_name": "grafana-token",
                        "secret_key": "credential",
                        "secret_mount_root": str(tmp_path / "grafana-token"),
                        "artifact_directory": str(tmp_path / "grafana-artifacts"),
                        "credential_variable_name": "GRAFANA_TOKEN",
                        "webhook_signing_secret_variable_name": "GRAFANA_WEBHOOK_SECRET",
                        "webhook_secret_namespace": "fyralis",
                        "webhook_secret_name": "grafana-webhook",
                        "webhook_secret_key": "webhook-signing-secret",
                        "webhook_secret_mount_root": str(tmp_path / "grafana-webhook"),
                    }
                ],
            }
        )
    )
    observed: dict[str, Any] = {}

    def compose(environment: dict[str, str], **values: Any) -> RoleProcess:
        observed.update(values)
        return RoleProcess(
            settings=load_role_settings(RuntimeRole.RAW_NORMALIZER, environment)
        )

    monkeypatch.setattr(runtime, "compose_concrete_raw_normalizer_role_process", compose)
    environment = {
        **_environment(enabled=True),
        "FYRALIS_SOURCE_ONBOARDING_CONFIG": str(config_path),
        "FYRALIS_DATABASE_URL": "postgresql://db/fyralis",
        "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "kafka.internal:9093",
        "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL": "SSL",
        "FYRALIS_RAW_S3_BUCKET": "fyralis-raw",
        "FYRALIS_RAW_S3_REGION": "us-east-1",
        "FYRALIS_RAW_S3_RETENTION_CLASS": "raw-30d",
    }

    compose_environment_source_raw_normalizer_role_process(
        environment,
        now=lambda: pytest.fail("composition read the clock"),
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )

    assert observed["capabilities"].sources == ("grafana",)


def test_enabled_role_registers_figma_with_shared_raw_reader_binding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fyralis.app import source_raw_normalizer_runtime_environment as runtime

    config_path = tmp_path / "source-onboarding.json"
    config_path.write_text(
        json.dumps(
            {
                "tenant_id": "tenant-acme",
                "origin": "https://fyralis.example",
                "machine_raw_custody": {
                    "s3": {
                        "bucket": "fyralis-raw",
                        "region": "us-east-1",
                        "retention_class": "raw-30d",
                    },
                    "kafka": {
                        "bootstrap_servers": "kafka.internal:9093",
                        "client_id": "fyralis-machine-onboarding-v1",
                        "security_protocol": "SSL",
                    },
                },
                "machine_sources": [
                    {
                        "source_key": "figma",
                        "source_instance_id": "figma:acme",
                        "connector_installation_id": "figma-acme",
                        "installation_generation": 1,
                        "canary_item_limit": 10,
                        "secret_namespace": "fyralis",
                        "secret_name": "figma-token",
                        "secret_key": "credential",
                        "secret_mount_root": str(tmp_path / "figma-token"),
                        "artifact_directory": str(tmp_path / "figma-artifacts"),
                        "required_compartments": ["design"],
                            "operator_id": "operator-1",
                            "cycle_id": "0123456789abcdef0123456789abcdef",
                            "webhook_secret_namespace": "fyralis",
                            "webhook_secret_name": "figma-webhook",
                            "webhook_secret_mount_root": str(tmp_path / "figma-webhook"),
                    },
                    {
                        "source_key": "ashby",
                        "source_instance_id": "ashby:acme",
                        "connector_installation_id": "ashby-acme",
                        "installation_generation": 1,
                        "canary_item_limit": 10,
                        "secret_namespace": "fyralis",
                        "secret_name": "ashby-token",
                        "secret_key": "credential",
                        "secret_mount_root": str(tmp_path / "ashby-token"),
                        "artifact_directory": str(tmp_path / "ashby-artifacts"),
                        "required_compartments": ["recruiting-private"],
                        "operator_id": "operator-1",
                        "cycle_id": "0123456789abcdef0123456789abcdef",
                        "webhook_secret_namespace": "fyralis",
                        "webhook_secret_name": "ashby-webhook",
                        "webhook_secret_mount_root": str(tmp_path / "ashby-webhook"),
                    },
                    {
                        "source_key": "hibob",
                        "source_instance_id": "hibob:acme",
                        "connector_installation_id": "hibob-acme",
                        "installation_generation": 1,
                        "canary_item_limit": 10,
                        "secret_namespace": "fyralis",
                        "secret_name": "hibob-token",
                        "secret_key": "credential",
                        "secret_mount_root": str(tmp_path / "hibob-token"),
                        "artifact_directory": str(tmp_path / "hibob-artifacts"),
                        "required_compartments": ["hr-private"],
                        "native_credential_reference": "secret-ref:hibob/token",
                        "run_id": "production",
                        "operator_id": "operator-1",
                        "webhook_secret_namespace": "fyralis",
                        "webhook_secret_name": "hibob-webhook",
                        "webhook_secret_mount_root": str(tmp_path / "hibob-webhook"),
                    },
                    {
                        "source_key": "aws",
                        "source_instance_id": "aws:acme",
                        "connector_installation_id": "aws-acme",
                        "installation_generation": 2,
                        "canary_generation": 1,
                        "canary_item_limit": 10,
                        "secret_namespace": "fyralis",
                        "secret_name": "aws-bootstrap",
                        "secret_key": "credential",
                        "secret_mount_root": str(tmp_path / "aws-bootstrap"),
                        "artifact_directory": str(tmp_path / "aws-artifacts"),
                        "required_compartments": ["infra-private"],
                        "native_credential_reference": "secret-ref:aws/bootstrap",
                        "run_id": "production",
                        "workload_principal_arn": (
                            "arn:aws:iam::210987654321:role/FyralisWorkload"
                        ),
                        "external_id": "01234567-89ab-cdef-0123-456789abcdef",
                    }
                ],
            }
        )
    )
    observed: dict[str, Any] = {}

    def compose(environment: dict[str, str], **values: Any) -> RoleProcess:
        observed.update(values)
        return RoleProcess(
            settings=load_role_settings(RuntimeRole.RAW_NORMALIZER, environment)
        )

    monkeypatch.setattr(runtime, "compose_concrete_raw_normalizer_role_process", compose)
    environment = {
        **_environment(enabled=True),
        "FYRALIS_SOURCE_ONBOARDING_CONFIG": str(config_path),
        "FYRALIS_DATABASE_URL": "postgresql://db/fyralis",
        "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "kafka.internal:9093",
        "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL": "SSL",
        "FYRALIS_RAW_S3_BUCKET": "fyralis-raw",
        "FYRALIS_RAW_S3_REGION": "us-east-1",
        "FYRALIS_RAW_S3_RETENTION_CLASS": "raw-30d",
    }

    compose_environment_source_raw_normalizer_role_process(
        environment,
        now=lambda: pytest.fail("composition read the clock"),
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )

    assert observed["capabilities"].sources == ("figma", "ashby", "hibob", "aws")
    figma = next(
        item
        for item in observed["capabilities"].registrations
        if item.source == "figma"
    )
    assert figma.ingress_kinds == frozenset({"figma_rest", "figma_webhook"})
    assert callable(observed["bind_raw_object_reader"])
