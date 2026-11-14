from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from io import StringIO

import pytest

from fyralis.app.cli import main
from fyralis.app.commands import (
    ROLE_SPECS,
    CredentialClass,
    DeploymentGate,
    RuntimeRole,
    approved_role_commands,
    role_inspection,
)
from fyralis.app.settings import load_role_settings
from fyralis.app.worker import (
    ProbeKind,
    RoleDisabledError,
    RoleRuntimeUnavailableError,
    compose_role_process,
)

EXPECTED_ROLES = (
    RuntimeRole.WEBHOOK_API,
    RuntimeRole.POLL_BACKFILL,
    RuntimeRole.RAW_NORMALIZER,
    RuntimeRole.EVIDENCE_COORDINATOR,
    RuntimeRole.IDENTITY_REPAIR_REDRIVE,
    RuntimeRole.ASSIMILATION,
    RuntimeRole.RECONCILIATION,
    RuntimeRole.CODE_INDEX,
)


def _environment(
    role: RuntimeRole,
    *,
    role_enabled: str = "false",
    source_intake: str = "false",
    route_release: str = "false",
    think: str = "false",
) -> dict[str, str]:
    return {
        "FYRALIS_ROLE": role.value,
        "FYRALIS_RELEASE_VERSION": "0.1.0",
        "FYRALIS_ROLE_ENABLED": role_enabled,
        "FYRALIS_SOURCE_INTAKE_ENABLED": source_intake,
        "FYRALIS_ROUTE_RELEASE_ENABLED": route_release,
        "FYRALIS_THINK_ENABLED": think,
        "FYRALIS_DATABASE_CONNECTIONS_PER_POD": str(ROLE_SPECS[role].database_connections_per_pod),
    }


def test_role_catalog_is_closed_and_has_no_nominal_think_role() -> None:
    assert tuple(RuntimeRole) == EXPECTED_ROLES
    assert tuple(ROLE_SPECS) == EXPECTED_ROLES
    assert "think" not in {role.value for role in RuntimeRole}

    think_bearing = {spec.role for spec in ROLE_SPECS.values() if spec.think_bearing}
    assert think_bearing == {RuntimeRole.ASSIMILATION, RuntimeRole.RECONCILIATION}
    assert {
        spec.role for spec in ROLE_SPECS.values() if spec.runtime_available
    } == {
        RuntimeRole.WEBHOOK_API,
        RuntimeRole.POLL_BACKFILL,
        RuntimeRole.RAW_NORMALIZER,
        RuntimeRole.CODE_INDEX,
    }


def test_role_policy_separates_gates_credentials_and_database_ceilings() -> None:
    assert ROLE_SPECS[RuntimeRole.WEBHOOK_API].deployment_gate is DeploymentGate.SOURCE_INTAKE
    assert ROLE_SPECS[RuntimeRole.POLL_BACKFILL].deployment_gate is DeploymentGate.SOURCE_INTAKE
    assert ROLE_SPECS[RuntimeRole.RAW_NORMALIZER].deployment_gate is None
    assert ROLE_SPECS[RuntimeRole.EVIDENCE_COORDINATOR].deployment_gate is None
    assert ROLE_SPECS[RuntimeRole.IDENTITY_REPAIR_REDRIVE].deployment_gate is None
    assert ROLE_SPECS[RuntimeRole.ASSIMILATION].deployment_gate is DeploymentGate.THINK
    assert ROLE_SPECS[RuntimeRole.RECONCILIATION].deployment_gate is DeploymentGate.THINK

    assert ROLE_SPECS[RuntimeRole.WEBHOOK_API].credentials == frozenset(
        {
            CredentialClass.DATABASE,
            CredentialClass.RAW_CUSTODY,
            CredentialClass.RAW_TRANSPORT,
        }
    )
    assert ROLE_SPECS[RuntimeRole.WEBHOOK_API].database_connections_per_pod == 1
    assert ROLE_SPECS[RuntimeRole.POLL_BACKFILL].credentials == frozenset(
        {
            CredentialClass.DATABASE,
            CredentialClass.SOURCE,
            CredentialClass.RAW_CUSTODY,
            CredentialClass.RAW_TRANSPORT,
        }
    )
    assert ROLE_SPECS[RuntimeRole.POLL_BACKFILL].database_connections_per_pod == 2

    assert ROLE_SPECS[RuntimeRole.RAW_NORMALIZER].credentials == frozenset(
        {
            CredentialClass.DATABASE,
            CredentialClass.RAW_CUSTODY,
            CredentialClass.RAW_TRANSPORT,
            CredentialClass.NORMALIZED_TRANSPORT,
        }
    )
    assert ROLE_SPECS[RuntimeRole.RAW_NORMALIZER].database_connections_per_pod == 1

    assert ROLE_SPECS[RuntimeRole.EVIDENCE_COORDINATOR].credentials == frozenset(
        {CredentialClass.DATABASE, CredentialClass.NORMALIZED_TRANSPORT}
    )
    assert ROLE_SPECS[RuntimeRole.IDENTITY_REPAIR_REDRIVE].credentials == frozenset(
        {CredentialClass.DATABASE}
    )
    for role in (RuntimeRole.ASSIMILATION, RuntimeRole.RECONCILIATION):
        assert ROLE_SPECS[role].credentials == frozenset(
            {CredentialClass.DATABASE, CredentialClass.MODEL}
        )
        assert ROLE_SPECS[role].database_connections_per_pod == 1

    model_roles = {
        spec.role for spec in ROLE_SPECS.values() if CredentialClass.MODEL in spec.credentials
    }
    source_roles = {
        spec.role for spec in ROLE_SPECS.values() if CredentialClass.SOURCE in spec.credentials
    }
    assert model_roles == {RuntimeRole.ASSIMILATION, RuntimeRole.RECONCILIATION}
    assert source_roles == {RuntimeRole.POLL_BACKFILL, RuntimeRole.CODE_INDEX}
    assert model_roles.isdisjoint(source_roles)


def test_role_inspection_is_deterministic_and_contains_no_secret_values() -> None:
    first = role_inspection()
    second = role_inspection()

    assert first == second
    assert json.dumps(first, sort_keys=True, separators=(",", ":")) == json.dumps(
        second, sort_keys=True, separators=(",", ":")
    )
    serialized = json.dumps(first)
    assert "database_url" not in serialized.casefold()
    assert "credential_value" not in serialized.casefold()
    assert [role["name"] for role in first["roles"]] == [role.value for role in EXPECTED_ROLES]


def test_role_command_surface_is_exact_and_contains_no_think_command() -> None:
    expected = ["fyralis roles inspect"]
    for role in EXPECTED_ROLES:
        expected.extend(
            (
                f"fyralis role run {role.value}",
                f"fyralis role probe {role.value} live",
                f"fyralis role probe {role.value} ready",
            )
        )

    assert list(approved_role_commands()) == expected
    assert all(command != "fyralis role run think" for command in expected)


@pytest.mark.parametrize("role", EXPECTED_ROLES)
def test_settings_are_strict_role_bound_and_default_off(role: RuntimeRole) -> None:
    settings = load_role_settings(role, _environment(role))

    assert settings.role is role
    assert settings.release_version == "0.1.0"
    assert settings.role_enabled is False
    assert settings.source_intake_enabled is False
    assert settings.route_release_enabled is False
    assert settings.think_enabled is False
    assert settings.execution_enabled is False
    assert settings.database_connections_per_pod == ROLE_SPECS[role].database_connections_per_pod


@pytest.mark.parametrize(
    ("role", "overrides", "expected"),
    [
        (RuntimeRole.WEBHOOK_API, {"role_enabled": "true", "source_intake": "true"}, True),
        (RuntimeRole.WEBHOOK_API, {"role_enabled": "true"}, False),
        (RuntimeRole.RAW_NORMALIZER, {"role_enabled": "true"}, True),
        (RuntimeRole.EVIDENCE_COORDINATOR, {"role_enabled": "true"}, True),
        (RuntimeRole.IDENTITY_REPAIR_REDRIVE, {"role_enabled": "true"}, True),
        (RuntimeRole.ASSIMILATION, {"role_enabled": "true", "think": "true"}, True),
        (RuntimeRole.RECONCILIATION, {"role_enabled": "true"}, False),
    ],
)
def test_execution_gate_does_not_couple_drain_or_storage_to_source_intake(
    role: RuntimeRole,
    overrides: dict[str, str],
    expected: bool,
) -> None:
    settings = load_role_settings(role, _environment(role, **overrides))

    assert settings.execution_enabled is expected


@pytest.mark.parametrize("value", ["", "0", "1", "TRUE", "yes", "False"])
def test_settings_reject_noncanonical_boolean_values(value: str) -> None:
    environment = _environment(RuntimeRole.ASSIMILATION)
    environment["FYRALIS_THINK_ENABLED"] = value

    with pytest.raises(ValueError, match="FYRALIS_THINK_ENABLED"):
        load_role_settings(RuntimeRole.ASSIMILATION, environment)


def test_settings_reject_role_substitution_version_drift_and_quota_drift() -> None:
    environment = _environment(RuntimeRole.ASSIMILATION)
    environment["FYRALIS_ROLE"] = RuntimeRole.RECONCILIATION.value
    with pytest.raises(ValueError, match="FYRALIS_ROLE"):
        load_role_settings(RuntimeRole.ASSIMILATION, environment)

    environment = _environment(RuntimeRole.ASSIMILATION)
    environment["FYRALIS_RELEASE_VERSION"] = "0.2.0"
    with pytest.raises(ValueError, match="FYRALIS_RELEASE_VERSION"):
        load_role_settings(RuntimeRole.ASSIMILATION, environment)

    environment = _environment(RuntimeRole.ASSIMILATION)
    environment["FYRALIS_DATABASE_CONNECTIONS_PER_POD"] = "2"
    with pytest.raises(ValueError, match="FYRALIS_DATABASE_CONNECTIONS_PER_POD"):
        load_role_settings(RuntimeRole.ASSIMILATION, environment)


class _SecretRejectingEnvironment(Mapping[str, str]):
    def __init__(self, values: dict[str, str]) -> None:
        self._values = values

    def __getitem__(self, key: str) -> str:
        if "CREDENTIAL" in key or key.endswith("DATABASE_URL"):
            raise AssertionError(f"secret value was read: {key}")
        return self._values[key]

    def __iter__(self) -> Iterator[str]:
        raise AssertionError("settings loader must not enumerate the process environment")

    def __len__(self) -> int:
        return len(self._values)


def test_fail_closed_composition_does_not_read_credentials_or_open_runtime() -> None:
    role = RuntimeRole.ASSIMILATION
    disabled = compose_role_process(role, _SecretRejectingEnvironment(_environment(role)))
    with pytest.raises(RoleDisabledError, match="disabled"):
        disabled.run()

    enabled_environment = _environment(role, role_enabled="true", think="true")
    enabled = compose_role_process(role, _SecretRejectingEnvironment(enabled_environment))
    with pytest.raises(RoleRuntimeUnavailableError, match="no bound runtime"):
        enabled.run()

    assert enabled.probe(ProbeKind.LIVE).ok is True
    assert enabled.probe(ProbeKind.READY).ok is False
    assert enabled.probe(ProbeKind.READY).status == "runtime_unavailable"


def test_cli_inspects_and_probes_roles_without_exposing_or_selecting_a_provider() -> None:
    stdout = StringIO()
    assert main(["roles", "inspect"], stdout=stdout) == 0
    assert json.loads(stdout.getvalue()) == role_inspection()

    environment = _environment(RuntimeRole.ASSIMILATION)
    stdout = StringIO()
    assert (
        main(
            ["role", "probe", RuntimeRole.ASSIMILATION.value, "live"],
            stdout=stdout,
            environ=environment,
        )
        == 0
    )
    assert json.loads(stdout.getvalue())["status"] == "configured"

    stdout = StringIO()
    assert (
        main(
            ["role", "probe", RuntimeRole.ASSIMILATION.value, "ready"],
            stdout=stdout,
            environ=environment,
        )
        == 1
    )
    assert json.loads(stdout.getvalue())["status"] == "disabled"

    stderr = StringIO()
    assert (
        main(
            ["role", "run", RuntimeRole.ASSIMILATION.value],
            stderr=stderr,
            environ=environment,
        )
        == 78
    )
    assert "disabled" in stderr.getvalue()
    assert "credential" not in stderr.getvalue().casefold()

    with pytest.raises(SystemExit, match="2"):
        main(["role", "run", "think"], environ=environment)
