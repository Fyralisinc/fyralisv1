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


def real_public_file(tmp_path: Path, method: str = "database") -> Path:
    from fyralis.app.sap_b1_source_composition import authority_digest, parse_config

    common = {
        "method": method,
        "company_db": "FIXTURE_ALPHA",
        "credential_ref": "secret://fixture/sap",
        "profile_version": "sap-b1-real-schema-v2",
        "projection_version": "sap-b1-four-resource-core-v2",
        "udf_policy": "exclude_all_v2",
        "visibility_policy_ref": "fixture:visibility",
        "independent_control_ref": "fixture:controls",
        "stable_extract_id": "fixture:extract",
        "cutoff_ref": "fixture:cutoff",
        "consistency": "immutable_fixture",
    }
    if method == "database":
        common.update(
            {
                "schema_version": "sap-b1-database-config-v2",
                "engine": "sqlserver",
                "host": "db.fixture.test",
                "port": 1433,
                "database": "FIXTURE_ALPHA",
                "schema_name": "dbo",
                "driver_profile": {
                    "name": "odbc18",
                    "version": "18.5.1",
                    "artifact_sha256": "a" * 64,
                },
                "tls": {"ca_ref": "fixture:ca"},
                "authentication": "database_credentials",
                "query_set_version": "sap-b1-four-resource-select-v2",
            }
        )
    else:
        common.update(
            {
                "schema_version": "sap-b1-di-api-config-v2",
                "server": {"db_server_type": "dst_MSSQL2019", "host": "sap.fixture.test"},
                "sld_server": "sld.fixture.test",
                "sld_port": 40000,
                "windows_identity_ref": "fixture:windows",
                "authentication": "sld_company_credentials",
                "enumeration_version": "sap-b1-four-resource-select-v2",
                "sdk_profile": {
                    "b1_patch": "10.0-FP2608",
                    "sdk_version": "10.0.2608",
                    "bitness": 64,
                    "windows_version": "Windows2022",
                    "expected_company_version": 1000260,
                    "approved_manifest_sha256": "b" * 64,
                },
            }
        )
    configs = [
        {**common, "resource": r} for r in ("Items", "BusinessPartners", "Orders", "Invoices")
    ]
    config = parse_config(configs[0])
    public, _ = approved_file(tmp_path)
    installation = json.loads(public.read_text())["installation"]
    installation.update(
        authority_digest=authority_digest(config), credential_reference=config.credential_ref
    )
    public.write_text(json.dumps({"installation": installation, "configs": configs}))
    return public


@pytest.mark.parametrize("method", ["database", "di_api"])
@pytest.mark.parametrize(
    "role",
    [RuntimeRole.POLL_BACKFILL, RuntimeRole.RAW_NORMALIZER, RuntimeRole.EVIDENCE_COORDINATOR],
)
def test_real_configuration_composes_without_source_files_or_dependencies(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    local_boundaries: list[str],
    method: str,
    role: RuntimeRole,
) -> None:
    import builtins

    public = real_public_file(tmp_path, method)
    original_import = builtins.__import__

    def guarded(name: str, *args: Any, **kwargs: Any) -> Any:
        assert name not in {
            "pyodbc",
            "hdbcli",
            "win32com",
            "fyralis.connectors.sap_b1.database_v2",
            "fyralis.connectors.sap_b1.di_api_v2",
        }
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded)
    seen = []
    if role == RuntimeRole.POLL_BACKFILL:

        def recover(self: SapB1CloudExecutorV1, **kwargs: Any) -> object:
            self._validate()
            assert self.alternate_page_reader is not None
            seen.append(self.config.resource)
            return object()

        monkeypatch.setattr(SapB1CloudExecutorV1, "process_one", recover)
    if role == RuntimeRole.EVIDENCE_COORDINATOR:
        original = runtime.build_sap_b1_evidence_worker_v1

        def evidence(**kwargs: Any) -> Any:
            assert len(next(iter(kwargs["bindings"].values()))) == 4
            seen.append("bindings")
            return original(**kwargs)

        monkeypatch.setattr(runtime, "build_sap_b1_evidence_worker_v1", evidence)
    process = runtime.compose_configured_sap_b1_role_process(
        role,
        environment(role),
        config_path=str(public),
        credential_file=None,
        ca_file="/missing/provider-ca",
        adapter_file="/missing/local-adapter",
        shutdown_requested=lambda: False,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )
    assert process.runtime is not None
    for _ in range(4):
        process.runtime.process_one()
    process.close()
    if role == RuntimeRole.POLL_BACKFILL:
        assert seen == ["Items", "BusinessPartners", "Orders", "Invoices"]
    if role == RuntimeRole.EVIDENCE_COORDINATOR:
        assert seen == ["bindings"]


@pytest.mark.parametrize(
    "fault",
    [
        "version",
        "missing_version",
        "schema_type",
        "method_type",
        "method",
        "credential",
        "digest",
        "duplicate",
    ],
)
def test_real_configuration_rejects_changed_binding_before_transports_then_corrects(
    tmp_path: Path, local_boundaries: list[str], fault: str
) -> None:
    public = real_public_file(tmp_path)
    correct = public.read_text()
    value = json.loads(correct)
    if fault == "version":
        value["configs"][0]["schema_version"] = "unknown"
    elif fault == "missing_version":
        del value["configs"][0]["schema_version"]
    elif fault == "schema_type":
        value["configs"][0]["schema_version"] = ["must-not-leak"]
    elif fault == "method_type":
        value["configs"][0]["method"] = {"Password": "must-not-leak"}
    elif fault == "method":
        value["configs"][0]["method"] = "service_layer"
    elif fault == "credential":
        value["configs"][0]["credential_ref"] = "secret://other"
    elif fault == "digest":
        value["configs"][0]["host"] = "other.test"
    else:
        value["configs"][1] = value["configs"][0]
    public.write_text(json.dumps(value))

    def compose() -> Any:
        return runtime.compose_configured_sap_b1_role_process(
            RuntimeRole.RAW_NORMALIZER,
            environment(RuntimeRole.RAW_NORMALIZER),
            config_path=str(public),
            credential_file=None,
            ca_file=None,
            shutdown_requested=lambda: False,
            idle_wait=lambda: None,
            readiness=lambda: True,
        )

    with pytest.raises(ValueError) as error:
        compose()
    assert str(error.value) == "SAP approved configuration binding differs"
    assert local_boundaries == []
    public.write_text(correct)
    process = compose()
    assert process.runtime is not None
    process.runtime.process_one()
    process.close()
    assert "poll" in local_boundaries


def test_explicit_service_layer_wrapper_preserves_legacy_config_and_digest(tmp_path: Path) -> None:
    public, _ = approved_file(tmp_path)
    original = runtime._approved_configuration(str(public))
    value = json.loads(public.read_text())
    value["configs"] = [{"method": "service_layer", "config": value["configs"][0]}]
    public.write_text(json.dumps(value))
    assert runtime._approved_configuration(str(public)) == original


class _RuntimeDatabaseSession:
    def __init__(self, trace_path: str):
        self.trace = Path(trace_path)

    def event(self, name: str) -> None:
        with self.trace.open("a") as stream:
            stream.write(name + "\n")

    def identity(self) -> tuple[str, str]:
        self.event("identity")
        return "FIXTURE_ALPHA", "dbo"

    def schema(self) -> tuple[Any, ...]:
        self.event("schema")
        # Independent selected SQL catalog fields; no production mapper oracle.
        return tuple(
            ("OITM", *row, True, False)
            for row in (
                ("ItemCode", "NVARCHAR", 50, 0, 0, False),
                ("ItemName", "NVARCHAR", 200, 0, 0, True),
                ("validFor", "VARCHAR", 1, 0, 0, True),
                ("UpdateDate", "DATETIME", 8, 0, 0, True),
                ("UpdateTS", "INT", 4, 10, 0, True),
                ("AvgPrice", "DECIMAL", 17, 19, 6, True),
            )
        )

    def select(self, sql: str, parameters: tuple[Any, ...]) -> tuple[Any, ...]:
        assert "[dbo].[OITM]" in sql and parameters == ()
        self.event("query")
        from decimal import Decimal

        return (("RUNTIME-001", "सामग्री", "Y", None, None, Decimal("1.000001")),)

    def cancel(self) -> None:
        self.event("cancel")

    def close(self) -> None:
        self.event("cleanup")


class _RuntimeDatabaseFactory:
    def __init__(self, trace_path: str):
        self.trace_path = trace_path

    def __call__(self, config: Any, credentials: Any) -> _RuntimeDatabaseSession:
        assert config.resource == "Items" and credentials.password == "fabricated-only"
        session = _RuntimeDatabaseSession(self.trace_path)
        session.event("connect")
        return session


def test_lazy_adapter_refusal_and_explicit_correction_reaches_selected_callback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, local_boundaries: list[str]
) -> None:
    from decimal import Decimal

    from fyralis import connectors
    from fyralis.connectors import SapB1Failure

    public = real_public_file(tmp_path)
    value = json.loads(public.read_text())
    value["configs"] = value["configs"][:1]
    public.write_text(json.dumps(value))
    secret = tmp_path / "mounted-secret.json"
    credential = json.loads(secret.read_text())
    credential["credential_reference"] = value["installation"]["credential_reference"]
    secret.write_text(json.dumps(credential))
    adapter = tmp_path / "adapter.json"
    trace = tmp_path / "driver-trace.txt"

    # Replace only the optional vendor connection boundary; use the actual V2 worker/codec.
    monkeypatch.setattr(
        connectors, "Odbc18Factory", lambda **kwargs: _RuntimeDatabaseFactory(str(trace))
    )

    def capture(self: SapB1CloudExecutorV1, **kwargs: Any) -> Any:
        self._validate()
        assert self.alternate_page_reader is not None
        return self.alternate_page_reader("", lambda: None)

    monkeypatch.setattr(SapB1CloudExecutorV1, "process_one", capture)
    process = runtime.compose_configured_sap_b1_role_process(
        RuntimeRole.POLL_BACKFILL,
        environment(RuntimeRole.POLL_BACKFILL),
        config_path=str(public),
        credential_file=str(secret),
        ca_file=None,
        adapter_file=str(adapter),
        shutdown_requested=lambda: False,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )
    assert process.runtime is not None
    with pytest.raises(SapB1Failure, match="local_adapter_configuration_invalid"):
        process.runtime.process_one()
    assert not trace.exists()
    adapter.write_text(
        json.dumps(
            {
                "schema_version": "sap-b1-local-adapter-v1",
                "method": "database",
                "engine": "sqlserver",
                "parameters": {
                    "driver_path": "/approved/driver.so",
                    "bridge_sha256": "a" * 64,
                    "ca_ref": "fixture:ca",
                    "system_ca_sha256": "b" * 64,
                },
            }
        )
    )
    page = process.runtime.process_one()
    assert page.records == (
        {
            "ItemCode": "RUNTIME-001",
            "ItemName": "सामग्री",
            "validFor": "Y",
            "UpdateDate": None,
            "UpdateTS": None,
            "AvgPrice": Decimal("1.000001"),
        },
    )
    assert page.cycle_complete and page.physical_contacts == 5
    assert trace.read_text().splitlines() == ["connect", "identity", "schema", "query", "cleanup"]
    process.close()
    assert local_boundaries[-2:] == ["publisher-close", "objects-close"]


def test_local_artifact_check_refusal_and_correction_does_not_compose_roles_or_resolve_secrets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from fyralis.app import sap_b1_source_composition as composition

    public = real_public_file(tmp_path)
    adapter = tmp_path / "local.json"
    args = [
        "--role",
        "poll-backfill",
        "--config",
        str(public),
        "--adapter-file",
        str(adapter),
        "--credential-file",
        "/must/not/read",
        "--check-provider-readiness",
    ]
    monkeypatch.setattr(
        runtime,
        "compose_configured_sap_b1_role_process",
        lambda *a, **k: pytest.fail("role composition forbidden"),
    )
    assert runtime.main(args) == 2
    assert json.loads(capsys.readouterr().out) == {
        "source": "sap_b1",
        "local_artifacts_verified": False,
    }
    adapter.write_text("{}")
    seen: list[str] = []
    monkeypatch.setattr(
        composition, "verify_local_artifacts", lambda config, value: seen.append(config.resource)
    )
    assert runtime.main(args) == 0
    assert seen == ["Items", "BusinessPartners", "Orders", "Invoices"]
    assert json.loads(capsys.readouterr().out) == {
        "source": "sap_b1",
        "local_artifacts_verified": True,
    }


@pytest.mark.parametrize("fault", ["extra", "method", "engine", "parameter", "relative", "hash"])
def test_closed_adapter_manifest_corrects_without_resolving_or_importing_driver(
    tmp_path: Path, fault: str
) -> None:
    from fyralis.app.sap_b1_source_composition import adapter_parameters
    from fyralis.connectors import SapB1Failure

    public = real_public_file(tmp_path)
    _, configs = runtime._approved_configuration(str(public))
    value = {
        "schema_version": "sap-b1-local-adapter-v1",
        "method": "database",
        "engine": "sqlserver",
        "parameters": {
            "driver_path": "/approved/driver.so",
            "bridge_sha256": "a" * 64,
            "ca_ref": "fixture:ca",
            "system_ca_sha256": "b" * 64,
        },
    }
    correct = json.loads(json.dumps(value))
    if fault == "extra":
        value["Password"] = "must-not-leak"
    elif fault == "method":
        value["method"] = "di_api"
    elif fault == "engine":
        value["engine"] = "hana"
    elif fault == "parameter":
        value["parameters"]["connection_string"] = "must-not-leak"
    elif fault == "relative":
        value["parameters"]["driver_path"] = "relative.so"
    else:
        value["parameters"]["bridge_sha256"] = "must-not-leak"
    with pytest.raises(SapB1Failure) as error:
        adapter_parameters(configs[0], value)
    assert str(error.value) == "sap_b1 local_adapter_configuration_invalid"
    assert adapter_parameters(configs[0], correct) == correct["parameters"]


def test_configured_hana_local_artifact_check_accepts_relative_members_without_import(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import hashlib
    from types import SimpleNamespace

    from fyralis.app.sap_b1_source_composition import authority_digest, parse_config
    from fyralis.connectors.sap_b1 import database_hana

    public = real_public_file(tmp_path)
    package = tmp_path / "hdbcli"
    package.mkdir()
    pins = []
    for name in ("__init__.py", "dbapi.py", "resultrow.py", "__pycache__/dbapi.cpython-312.pyc"):
        path = package / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b"inert; never import or execute")
        pins.append([name, hashlib.sha256(path.read_bytes()).hexdigest()])
    native = tmp_path / "pyhdbcli.abi3.so"
    native.write_bytes(b"inert native placeholder")
    trust, key = tmp_path / "trust.pem", tmp_path / "key.pem"
    trust.write_bytes(b"inert trust")
    key.write_bytes(b"inert key")
    value = json.loads(public.read_text())
    for config in value["configs"]:
        config.update(
            engine="hana",
            database="TENANTDB",
            schema_name="FIXTURE_ALPHA",
            driver_profile={
                "name": "hdbcli",
                "version": "2.28.22",
                "artifact_sha256": hashlib.sha256(native.read_bytes()).hexdigest(),
            },
        )
    value["installation"]["authority_digest"] = authority_digest(parse_config(value["configs"][0]))
    public.write_text(json.dumps(value))
    adapter = tmp_path / "hana-local.json"
    adapter.write_text(
        json.dumps(
            {
                "schema_version": "sap-b1-local-adapter-v1",
                "method": "database",
                "engine": "hana",
                "parameters": {
                    "package_pins": pins,
                    "ca_ref": "fixture:ca",
                    "trust_store_path": str(trust),
                    "trust_store_sha256": hashlib.sha256(trust.read_bytes()).hexdigest(),
                    "key_store_path": str(key),
                    "key_store_sha256": hashlib.sha256(key.read_bytes()).hexdigest(),
                },
            }
        )
    )
    monkeypatch.setattr(
        database_hana,
        "find_spec",
        lambda name: SimpleNamespace(
            origin=str(package / "__init__.py" if name == "hdbcli" else native)
        ),
    )
    original_import = database_hana.importlib.import_module

    def refuse_client_import(name: str, *args: Any, **kwargs: Any) -> Any:
        if name in {"hdbcli", "hdbcli.dbapi", "pyhdbcli"}:
            pytest.fail("local artifact verification imported the client")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(database_hana.importlib, "import_module", refuse_client_import)
    assert (
        runtime.main(
            [
                "--role",
                "poll-backfill",
                "--config",
                str(public),
                "--adapter-file",
                str(adapter),
                "--credential-file",
                "/must/not/read",
                "--check-provider-readiness",
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out) == {
        "source": "sap_b1",
        "local_artifacts_verified": True,
    }


@pytest.mark.parametrize(
    "member",
    [
        "/tmp/dbapi.py",
        "../dbapi.py",
        "__pycache__/../dbapi.pyc",
        "__pycache__/nested/file.pyc",
        "__pycache__\\file.pyc",
        "unapproved.py",
    ],
)
def test_hana_package_member_grammar_refuses_unsafe_names_then_corrects(
    tmp_path: Path, member: str
) -> None:
    from fyralis.app.sap_b1_source_composition import adapter_parameters, parse_config
    from fyralis.connectors import SapB1Failure

    public = real_public_file(tmp_path)
    value = json.loads(public.read_text())["configs"][0]
    value.update(
        engine="hana",
        database="TENANTDB",
        schema_name="FIXTURE_ALPHA",
        driver_profile={"name": "hdbcli", "version": "2.28.22", "artifact_sha256": "a" * 64},
    )
    config = parse_config(value)
    adapter = {
        "schema_version": "sap-b1-local-adapter-v1",
        "method": "database",
        "engine": "hana",
        "parameters": {
            "package_pins": [[member, "a" * 64]],
            "ca_ref": "fixture:ca",
            "trust_store_path": "/approved/trust",
            "trust_store_sha256": "b" * 64,
            "key_store_path": "/approved/key",
            "key_store_sha256": "c" * 64,
        },
    }
    with pytest.raises(SapB1Failure, match="local_adapter_configuration_invalid"):
        adapter_parameters(config, adapter)
    adapter["parameters"]["package_pins"] = [["dbapi.py", "a" * 64]]
    assert adapter_parameters(config, adapter)["package_pins"] == (("dbapi.py", "a" * 64),)


def test_packaged_helper_source_inventory_is_exact_and_contains_no_build_outputs() -> None:
    import tomllib

    root = Path(__file__).resolve().parents[2]
    configured = tomllib.loads((root / "pyproject.toml").read_text())["tool"]["hatch"]["build"][
        "targets"
    ]["wheel"]["force-include"]
    expected = {
        "Program.cs",
        "ComAutomation.cs",
        "ComFixtureAutomation.cs",
        "ComJson.cs",
        "ComMetadata.cs",
        "ComProjection.cs",
        "ComRows.cs",
        "ComSdkPreflight.cs",
        "ComSession.cs",
        "ComV2Protocol.cs",
        "ComWindows.cs",
        "ExpandedProjection.cs",
        "ExpandedMetadata.cs",
        "ExpandedSession.cs",
        "ExpandedFixture.cs",
        "ExpandedProtocol.cs",
        "expanded_metadata_v3.json",
        "SapB1DiHelper.csproj",
        "global.json",
        "README.md",
        "COM-V2.md",
    }
    helper = {
        source: target
        for source, target in configured.items()
        if source.startswith("services/sap-b1-di-helper/")
    }
    assert helper == {
        f"services/sap-b1-di-helper/{name}": f"fyralis/sap_b1_helper/{name}" for name in expected
    }
    assert {p.name for p in (root / "services/sap-b1-di-helper").glob("*.cs")} == {
        name for name in expected if name.endswith(".cs")
    }
    assert all((root / source).is_file() for source in helper)
    assert configured["src/fyralis/connectors/sap_b1/expanded_schema_v3.json"] == (
        "fyralis/connectors/sap_b1/expanded_schema_v3.json"
    )
