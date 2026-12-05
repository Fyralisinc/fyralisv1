"""Actual configured entrypoint and native role policy, with local injected transports."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from fyralis import __version__
from fyralis.app import sap_b1_runtime as runtime
from fyralis.app.commands import ROLE_SPECS, RuntimeRole
from fyralis.app.worker import RoleDisabledError
from fyralis.connectors.runtime import AcquisitionInstallationV1, KafkaRuntimeConfig
from fyralis.connectors.sap_b1.acquisition import SapB1CloudExecutorV1, sap_b1_authority_digest
from fyralis.connectors.sap_b1.types import SapB1ConfigV1
from fyralis.foundation import SourceInstanceId, TenantId


def environment(role: RuntimeRole) -> dict[str, str]:
    return {
        "FYRALIS_ROLE": role.value,
        "FYRALIS_RELEASE_VERSION": __version__,
        "FYRALIS_ROLE_ENABLED": "true",
        "FYRALIS_SOURCE_INTAKE_ENABLED": "true",
        "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
        "FYRALIS_THINK_ENABLED": "false",
        "FYRALIS_DATABASE_CONNECTIONS_PER_POD": str(ROLE_SPECS[role].database_connections_per_pod),
        "FYRALIS_DATABASE_URL": "postgresql://canonical@local/simulator",
        "FYRALIS_AUTHORITY_DATABASE_URL": "postgresql://authority@local/simulator",
    }


def approved_file(tmp_path: Path) -> tuple[Path, Path]:
    config = SapB1ConfigV1(
        service_root="https://127.0.0.1:4443/proxy/b1s/v2",
        company_db="FIXTURE_ALPHA",
        resource="Items",
    )
    installation = AcquisitionInstallationV1(
        tenant_id=TenantId("sap-tenant"),
        source_instance_id=SourceInstanceId("sap-fixture-source-a"),
        connector_installation_id="sap-install",
        installation_generation=1,
        source_type="sap_b1",
        authority_digest=sap_b1_authority_digest(config),
        credential_reference=config.credential_ref,
        enabled=True,
    )
    public = tmp_path / "approved.json"
    public.write_text(
        json.dumps(
            {
                "installation": installation.model_dump(mode="json"),
                "configs": [config.model_dump(mode="json")],
            }
        )
    )
    secret = tmp_path / "mounted-secret.json"
    secret.write_text(
        json.dumps(
            {
                "credential_reference": config.credential_ref,
                "CompanyDB": "FIXTURE_ALPHA",
                "UserName": "fixture_reader",
                "Password": "fabricated-only",
            }
        )
    )
    secret.chmod(0o600)
    assert "Password" not in public.read_text()
    return public, secret


@pytest.fixture
def local_boundaries(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    from fyralis import connectors
    from fyralis.app import source_poll_runtime_environment as helpers
    from fyralis.connectors import runtime as transports

    calls: list[str] = []

    class Consumer:
        def __init__(self, *args: Any, **kwargs: Any):
            calls.append("consumer:" + ",".join(kwargs["topics"]))

        def poll(self) -> None:
            calls.append("poll")

        def commit(self, *args: Any) -> None:
            calls.append("raw-commit")

        def commit_durable(self, *args: Any) -> None:
            calls.append("durable-commit")

        def retry_uncommitted(self, *args: Any) -> None:
            pass

        def close(self) -> None:
            calls.append("consumer-close")

    class Objects:
        def __init__(self, *args: Any, **kwargs: Any):
            calls.append("objects")

        def close(self) -> None:
            calls.append("objects-close")

    class Publisher:
        def __init__(self, *args: Any, **kwargs: Any):
            calls.append("publisher")

        def close(self) -> None:
            calls.append("publisher-close")

    monkeypatch.setattr(
        helpers,
        "_kafka_configuration",
        lambda env: KafkaRuntimeConfig(
            bootstrap_servers="127.0.0.1:9092",
            client_id="sap-test",
            security_protocol="PLAINTEXT",
            allow_insecure_plaintext=True,
        ),
    )
    monkeypatch.setattr(helpers, "_object_configuration", lambda env: object())
    monkeypatch.setattr(transports, "KafkaManualConsumer", Consumer)
    monkeypatch.setattr(transports, "KafkaConfirmedPublisher", Publisher)
    monkeypatch.setattr(transports, "S3RawObjectStore", Objects)
    # Imported aliases elsewhere remain untouched: this is explicit source-owned wiring.
    assert connectors is not None

    def capture(self: SapB1CloudExecutorV1, **kwargs: Any) -> object:
        self._validate()
        credential = self.resolve_credential(self.config.credential_ref)
        assert credential.company_db == self.config.company_db
        if kwargs.get("start_new_cycle"):
            calls.append("sap-refresh")
        calls.append("sap-capture:" + self.config.resource)
        return object()

    monkeypatch.setattr(SapB1CloudExecutorV1, "process_one", capture)
    return calls


@pytest.mark.parametrize(
    "role",
    [RuntimeRole.POLL_BACKFILL, RuntimeRole.RAW_NORMALIZER, RuntimeRole.EVIDENCE_COORDINATOR],
)
def test_configured_cli_runs_actual_role_once_with_source_identity_and_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, local_boundaries: list[str], role: RuntimeRole
) -> None:
    public, secret = approved_file(tmp_path)
    for key, value in environment(role).items():
        monkeypatch.setenv(key, value)
    args = ["--role", role.value, "--config", str(public), "--once"]
    if role == RuntimeRole.POLL_BACKFILL:
        args += ["--credential-file", str(secret)]
    assert runtime.main(args) == 0
    if role == RuntimeRole.POLL_BACKFILL:
        assert local_boundaries == [
            "objects",
            "publisher",
            "sap-capture:Items",
            "publisher-close",
            "objects-close",
        ]
    elif role == RuntimeRole.RAW_NORMALIZER:
        assert local_boundaries == [
            "consumer:fyralis.v1.raw.sap_b1",
            "objects",
            "publisher",
            "poll",
            "publisher-close",
            "objects-close",
            "consumer-close",
        ]
    else:
        assert local_boundaries == [
            "consumer:fyralis.v1.normalized.sap_b1,fyralis.v1.control.sap_b1",
            "poll",
            "consumer-close",
        ]


@pytest.mark.parametrize(
    "role",
    [RuntimeRole.POLL_BACKFILL, RuntimeRole.RAW_NORMALIZER, RuntimeRole.EVIDENCE_COORDINATOR],
)
def test_actual_role_settings_disabled_models_and_no_dependency_use(
    tmp_path: Path, local_boundaries: list[str], role: RuntimeRole
) -> None:
    public, secret = approved_file(tmp_path)
    env = environment(role)
    env["FYRALIS_ROLE_ENABLED"] = "false"
    process = runtime.compose_configured_sap_b1_role_process(
        role,
        env,
        config_path=str(public),
        credential_file=str(secret),
        ca_file=None,
        shutdown_requested=lambda: False,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )
    assert process.settings.role == role and not process.settings.think_enabled
    assert not process.settings.route_release_enabled and process.runtime is None
    with pytest.raises(RoleDisabledError):
        process.run()
    assert local_boundaries == []


@pytest.mark.parametrize("flag", ["FYRALIS_THINK_ENABLED", "FYRALIS_ROUTE_RELEASE_ENABLED"])
def test_models_or_release_rejected_before_dependencies(
    tmp_path: Path, local_boundaries: list[str], flag: str
) -> None:
    public, secret = approved_file(tmp_path)
    env = environment(RuntimeRole.POLL_BACKFILL)
    env[flag] = "true"
    with pytest.raises(ValueError, match="disabled"):
        runtime.compose_configured_sap_b1_role_process(
            RuntimeRole.POLL_BACKFILL,
            env,
            config_path=str(public),
            credential_file=str(secret),
            ca_file=None,
            shutdown_requested=lambda: False,
            idle_wait=lambda: None,
            readiness=lambda: True,
        )
    assert local_boundaries == []


def test_config_binding_rejection_before_external_dependencies(
    tmp_path: Path, local_boundaries: list[str]
) -> None:
    public, secret = approved_file(tmp_path)
    value = json.loads(public.read_text())
    value["configs"][0]["company_db"] = "FOREIGN"
    public.write_text(json.dumps(value))
    with pytest.raises(ValueError, match="binding"):
        runtime.compose_configured_sap_b1_role_process(
            RuntimeRole.POLL_BACKFILL,
            environment(RuntimeRole.POLL_BACKFILL),
            config_path=str(public),
            credential_file=str(secret),
            ca_file=None,
            shutdown_requested=lambda: False,
            idle_wait=lambda: None,
            readiness=lambda: True,
        )
    assert local_boundaries == []


def test_configured_refresh_is_explicit_and_consumed_once(
    tmp_path: Path, local_boundaries: list[str]
) -> None:
    public, secret = approved_file(tmp_path)
    process = runtime.compose_configured_sap_b1_role_process(
        RuntimeRole.POLL_BACKFILL,
        environment(RuntimeRole.POLL_BACKFILL),
        config_path=str(public),
        refresh=True,
        credential_file=str(secret),
        ca_file=None,
        shutdown_requested=lambda: False,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )
    assert process.runtime is not None
    for _ in range(3):
        process.runtime.process_one()
    process.close()
    assert local_boundaries.count("sap-refresh") == 1
    assert local_boundaries.count("sap-capture:Items") == 3


def test_cli_refresh_forwards_to_native_owner_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, local_boundaries: list[str]
) -> None:
    public, secret = approved_file(tmp_path)
    for key, value in environment(RuntimeRole.POLL_BACKFILL).items():
        monkeypatch.setenv(key, value)
    assert (
        runtime.main(
            [
                "--role",
                "poll-backfill",
                "--config",
                str(public),
                "--credential-file",
                str(secret),
                "--once",
                "--refresh",
            ]
        )
        == 0
    )
    assert local_boundaries.count("sap-refresh") == 1
    assert local_boundaries.count("sap-capture:Items") == 1


@pytest.mark.parametrize("case", ["oversize", "symlink", "permissions", "directory"])
def test_mounted_secret_is_bounded_regular_private_and_not_symlink(
    tmp_path: Path, case: str
) -> None:
    secret = tmp_path / "secret.json"
    secret.write_text("{}")
    secret.chmod(0o600)
    selected = secret
    if case == "oversize":
        secret.write_bytes(b" " * 16385)
    elif case == "permissions":
        secret.chmod(0o640)
    elif case == "symlink":
        selected = tmp_path / "link.json"
        selected.symlink_to(secret)
    else:
        selected = tmp_path
    with pytest.raises(ValueError, match="file invalid"):
        runtime._read_bounded_json(str(selected), limit=16384, private=True)


def test_public_config_byte_bound_before_external_dependencies(
    tmp_path: Path, local_boundaries: list[str]
) -> None:
    public = tmp_path / "oversize.json"
    public.write_bytes(b" " * 65537)
    with pytest.raises(ValueError, match="file invalid"):
        runtime.compose_configured_sap_b1_role_process(
            RuntimeRole.POLL_BACKFILL,
            environment(RuntimeRole.POLL_BACKFILL),
            config_path=str(public),
            credential_file=None,
            ca_file=None,
            shutdown_requested=lambda: False,
            idle_wait=lambda: None,
            readiness=lambda: True,
        )
    assert local_boundaries == []


def test_cli_emits_only_content_free_durable_operator_condition(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    local_boundaries: list[str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    from fyralis.connectors.runtime import (
        AcquisitionCaptureAttemptV1,
        AcquisitionCaptureResultV1,
        AcquisitionCursorV1,
    )

    public, secret = approved_file(tmp_path)
    for key, value in environment(RuntimeRole.POLL_BACKFILL).items():
        monkeypatch.setenv(key, value)
    # Only the consumed result fields are needed by the CLI emission boundary.
    result = AcquisitionCaptureResultV1.model_construct(
        attempt=AcquisitionCaptureAttemptV1.model_construct(
            provider_condition="sap_session_cleanup_required", capture_id="a" * 32
        ),
        cursor=AcquisitionCursorV1.model_construct(cursor_version=1),
    )
    monkeypatch.setattr(SapB1CloudExecutorV1, "process_one", lambda self, **kwargs: result)
    assert (
        runtime.main(
            [
                "--role",
                "poll-backfill",
                "--config",
                str(public),
                "--credential-file",
                str(secret),
                "--once",
            ]
        )
        == 0
    )
    output = capsys.readouterr().out
    assert json.loads(output) == {
        "source": "sap_b1",
        "condition": "sap_session_cleanup_required",
        "capture_id": "a" * 32,
        "cursor_version": 1,
    }
    assert (
        "FIXTURE_ALPHA" not in output
        and "Password" not in output
        and "fabricated-only" not in output
    )


def test_configured_same_company_two_endpoints_accepts_distinct_approved_opaque_sources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, local_boundaries: list[str]
) -> None:
    public, secret = approved_file(tmp_path)
    for key, value in environment(RuntimeRole.POLL_BACKFILL).items():
        monkeypatch.setenv(key, value)
    configured = json.loads(public.read_text())
    observed: list[tuple[str, str]] = []
    original = SapB1CloudExecutorV1.process_one

    def capture(self: SapB1CloudExecutorV1, **kwargs: Any) -> object:
        observed.append((str(self.installation.source_instance_id), self.config.service_root))
        return original(self, **kwargs)

    monkeypatch.setattr(SapB1CloudExecutorV1, "process_one", capture)
    for index, source in enumerate(("sap-fixture-source-a", "sap-fixture-source-b")):
        configured["installation"]["source_instance_id"] = source
        configured["installation"]["connector_installation_id"] = "sap-install-" + str(index)
        configured["configs"][0]["service_root"] = f"https://127.0.0.1:{4443 + index}/proxy/b1s/v2"
        config = SapB1ConfigV1.model_validate(configured["configs"][0])
        configured["installation"]["authority_digest"] = sap_b1_authority_digest(config)
        public.write_text(json.dumps(configured))
        assert (
            runtime.main(
                [
                    "--role",
                    "poll-backfill",
                    "--config",
                    str(public),
                    "--credential-file",
                    str(secret),
                    "--once",
                ]
            )
            == 0
        )
    assert observed == [
        ("sap-fixture-source-a", "https://127.0.0.1:4443/proxy/b1s/v2"),
        ("sap-fixture-source-b", "https://127.0.0.1:4444/proxy/b1s/v2"),
    ]
    assert local_boundaries.count("sap-capture:Items") == 2
