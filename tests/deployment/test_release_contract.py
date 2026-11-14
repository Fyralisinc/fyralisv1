import json
import re
import tomllib
from copy import deepcopy
from io import StringIO
from pathlib import Path

import pytest

from fyralis import __version__
from fyralis.app.cli import main
from fyralis.app.commands import approved_role_commands
from fyralis.app.database_access import database_access_policy_digest
from fyralis.app.release import (
    APPROVED_COMMANDS,
    build_release_manifest,
    load_release_policy,
    runtime_release_inspection,
    validate_release_manifest,
)

ROOT = Path(__file__).resolve().parents[2]
POLICY = ROOT / "deploy" / "release" / "policy.json"


def _locked_project() -> dict[str, object]:
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    return next(package for package in lock["package"] if package["name"] == "fyralis")


def test_one_authoritative_release_version() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())

    assert __version__ == "0.1.0"
    assert "version" not in project["project"]
    assert project["project"]["dynamic"] == ["version"]
    assert project["tool"]["hatch"]["version"]["path"] == "src/fyralis/__init__.py"
    assert project["project"]["requires-python"] == ">=3.12,<3.13"
    assert "version" not in _locked_project()


def test_release_policy_pins_every_external_artifact() -> None:
    policy = load_release_policy(POLICY)
    image = policy["image"]
    tools = policy["tools"]

    assert policy["schema_version"] == "fyralis-release-policy-v3"
    assert image["repository"] == "ghcr.io/fyralisinc/fyralis"
    assert image["platform"] == "linux/amd64"
    assert re.fullmatch(r"3\.12\.\d+", image["python_version"])
    assert image["build_base"] == (
        "mcr.microsoft.com/azurelinux/base/python:3.12.14-1-azl3.0.20260825-amd64@"
        "sha256:e78d836b08c26a523812686ca426c019a190d1d5c764aadf9e9fafffde5c72e9"
    )
    assert image["base"] == (
        "mcr.microsoft.com/azurelinux/distroless/python:"
        "3.12.14-1-nonroot-azl3.0.20260825-amd64@"
        "sha256:62e947ec7edfe308b97cebfab4e89e413c66a63ffcb3c021cb25ff3b70332639"
    )
    assert image["runtime_uid"] == 65532
    assert image["runtime_gid"] == 65532

    assert tools.keys() == {"uv", "syft", "grype", "cosign", "migration_database"}
    for tool in tools.values():
        assert re.fullmatch(r"[^@\s]+@sha256:[a-f0-9]{64}", tool["image"])
        assert tool["version"]
    assert tools["migration_database"]["major_version"] == 16
    assert tools["migration_database"]["provides_extension"] == "vector"

    assert tuple(policy["commands"]) == APPROVED_COMMANDS
    assert policy["sbom"] == {"format": "cyclonedx-json"}
    assert policy["signing"]["mode"] == "cosign-keyless-github-actions-oidc"
    assert policy["signing"]["issuer"] == "https://token.actions.githubusercontent.com"
    assert policy["signing"]["identity_regexp"] == (
        r"^https://github.com/Fyralisinc/fyralisv1/\.github/workflows/"
        r"release\.yml@refs/tags/v[0-9]+\.[0-9]+\.[0-9]+$"
    )
    assert policy["signing"]["require_digest_reference"] is True
    assert policy["vulnerability"]["maximum_database_age_hours"] == 24
    assert policy["vulnerability"]["fail_severities"] == ["High", "Critical"]
    assert policy["vulnerability"]["include_fixed"] is True
    assert policy["vulnerability"]["include_unfixed"] is True
    assert policy["vulnerability"]["exceptions"] == []


def test_superseded_pr_1a_release_policy_is_rejected(tmp_path: Path) -> None:
    policy = json.loads(POLICY.read_text())
    policy["schema_version"] = "fyralis-release-policy-v2"
    policy["commands"] = policy["commands"][:4]
    path = tmp_path / "policy.json"
    path.write_text(json.dumps(policy), encoding="utf-8")

    with pytest.raises(ValueError, match="unsupported release policy version"):
        load_release_policy(path)


@pytest.mark.parametrize(
    ("section", "field", "unsafe_value"),
    [
        ("image", "repository", "example.invalid/untrusted"),
        ("image", "platform", "linux/arm64"),
        (
            "image",
            "build_base",
            "python:3.12.14-slim-trixie@"
            "sha256:2fe5997d249a808b8eeea52c58a1dbffbba28754dc11699ef5c029f2d818ce79",
        ),
        (
            "image",
            "base",
            "python:3.12.14-slim-trixie@"
            "sha256:2fe5997d249a808b8eeea52c58a1dbffbba28754dc11699ef5c029f2d818ce79",
        ),
        (
            "image",
            "base",
            "python:3.12.14-alpine3.24@"
            "sha256:78e98729f8fc4099e53cffb3fe59fd15b18dfa4ace8c914dee0cefa5320068eb",
        ),
        ("image", "runtime_uid", 0),
        ("signing", "issuer", "https://issuer.invalid"),
        ("signing", "identity_regexp", ".*"),
        ("signing", "require_digest_reference", False),
        ("vulnerability", "maximum_database_age_hours", 48),
        ("vulnerability", "fail_severities", ["Critical"]),
        ("vulnerability", "include_fixed", False),
        ("vulnerability", "include_unfixed", False),
    ],
)
def test_release_policy_rejects_security_weakening(
    tmp_path: Path,
    section: str,
    field: str,
    unsafe_value: object,
) -> None:
    policy = json.loads(POLICY.read_text())
    weakened = deepcopy(policy)
    weakened[section][field] = unsafe_value
    path = tmp_path / "policy.json"
    path.write_text(json.dumps(weakened))

    with pytest.raises(ValueError, match="policy"):
        load_release_policy(path)


def test_cli_exposes_the_exact_pr_1b_command_surface(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["version"]) == 0
    assert capsys.readouterr().out.strip() == "0.1.0"

    assert main(["release", "inspect"]) == 0
    release = json.loads(capsys.readouterr().out)
    assert release["version"] == "0.1.0"
    assert release["commands"] == list(APPROVED_COMMANDS)

    assert main(["migrations", "inspect"]) == 0
    migrations = json.loads(capsys.readouterr().out)
    assert migrations["migration_count"] == 227
    assert len(migrations["migration_set_digest"]) == 64

    assert (
        "fyralis version",
        "fyralis release inspect",
        "fyralis migrations inspect",
        "fyralis migrations apply",
        *approved_role_commands(),
    ) == APPROVED_COMMANDS

    for forbidden in (["jira"], ["kafka"], ["worker"], ["think"]):
        with pytest.raises(SystemExit, match="2"):
            main(forbidden)


def test_migration_execution_fails_closed_without_database_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("FYRALIS_DATABASE_URL", raising=False)
    stderr = StringIO()

    with pytest.raises(SystemExit, match="2"):
        main(["migrations", "apply"], stderr=stderr)

    assert "FYRALIS_DATABASE_URL" in stderr.getvalue()


def test_release_manifest_is_strict_and_binds_one_digest() -> None:
    policy = load_release_policy(POLICY)
    digest = "a" * 64
    manifest = build_release_manifest(
        source_revision="529c223" + "0" * 33,
        source_tree_digest="b" * 64,
        uv_lock_digest="c" * 64,
        wheel_filename="fyralis-0.1.0-py3-none-any.whl",
        wheel_digest="d" * 64,
        image_digest=f"sha256:{digest}",
        sbom_digest="e" * 64,
        scan_report_digest="f" * 64,
        scan_database_built_at="2026-09-03T00:00:00Z",
    )

    validate_release_manifest(manifest, policy=policy)
    assert manifest["schema_version"] == "fyralis-release-manifest-v1"
    assert manifest["image"] == {
        "repository": "ghcr.io/fyralisinc/fyralis",
        "digest": f"sha256:{digest}",
        "platform": "linux/amd64",
    }
    assert manifest["runtime"] == {
        "python_version": "3.12.14",
        "base_image": policy["image"]["base"],
    }
    assert manifest["commands"] == list(APPROVED_COMMANDS)

    unknown = dict(manifest, unexpected=True)
    with pytest.raises(ValueError, match="unknown release manifest fields"):
        validate_release_manifest(unknown, policy=policy)

    tag_only = json.loads(json.dumps(manifest))
    tag_only["image"]["digest"] = "0.1.0"
    with pytest.raises(ValueError, match="image digest"):
        validate_release_manifest(tag_only, policy=policy)

    unverified_claim = json.loads(json.dumps(manifest))
    unverified_claim["signature"] = {
        "mode": policy["signing"]["mode"],
        "status": "verified_keyless",
        "bundle_digest": "0" * 64,
    }
    with pytest.raises(ValueError, match="external cryptographic verification"):
        validate_release_manifest(unverified_claim, policy=policy)

    superseded = json.loads(json.dumps(manifest))
    superseded["schema_version"] = "fyralis-release-manifest-v2"
    superseded["database_access"] = {
        "schema_version": "fyralis-database-access-policy-v1",
        "digest": database_access_policy_digest(),
    }
    with pytest.raises(ValueError, match="unsupported release manifest"):
        validate_release_manifest(superseded, policy=policy)


def test_release_inspection_validates_database_policy_before_reporting_digest(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def reject_policy() -> None:
        raise ValueError("database policy drift")

    monkeypatch.setattr("fyralis.app.release.load_database_access_policy", reject_policy)

    with pytest.raises(ValueError, match="database policy drift"):
        runtime_release_inspection()
