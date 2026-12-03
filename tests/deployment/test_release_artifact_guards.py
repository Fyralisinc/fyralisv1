import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from fyralis.app.release import build_release_manifest
from scripts.check_release import (
    check_archive_members,
    check_dependency_sources,
    check_deployment_sources,
    check_manifest_artifacts,
    check_migration_hash_lock,
    check_release_configuration,
    check_sbom,
)
from scripts.check_release import (
    main as release_check_main,
)

ROOT = Path(__file__).resolve().parents[2]


def test_release_check_rejects_an_orphan_scan_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    scan = tmp_path / "grype-report.json"
    scan.write_text("not a scan report", encoding="utf-8")

    assert release_check_main(["--scan-report", str(scan)]) == 1
    assert "--scan-report requires --manifest" in capsys.readouterr().out


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sbom_bytes() -> bytes:
    return json.dumps(
        {
            "bomFormat": "CycloneDX",
            "specVersion": "1.6",
            "components": [{"name": "fyralis", "version": "0.1.0"}],
        }
    ).encode("utf-8")


def test_release_inputs_have_no_donor_or_unlocked_dependency() -> None:
    assert check_dependency_sources(ROOT / "pyproject.toml", ROOT / "uv.lock") == []
    assert (
        check_migration_hash_lock(
            ROOT / "migrations", ROOT / "deploy" / "release" / "migrations.sha256"
        )
        == []
    )
    assert check_deployment_sources(ROOT / "deploy" / "helm" / "fyralis") == []


def test_deployment_source_guard_rejects_donor_and_override_escape_hatches(
    tmp_path: Path,
) -> None:
    chart = tmp_path / "chart"
    chart.mkdir()
    crds = chart / "crds"
    crds.mkdir()
    donor_path = chart / "files" / "fyraliscore"
    donor_path.mkdir(parents=True)
    (chart / "unsafe.yaml").write_text(
        "image: donor/fyraliscore:latest\nenvFrom: []\nextraEnv: []\ninitContainers: []\n",
        encoding="utf-8",
    )
    (crds / "unexpected.yaml").write_text("kind: CustomResourceDefinition\n", encoding="utf-8")
    (donor_path / "payload.txt").write_text("opaque\n", encoding="utf-8")

    violations = check_deployment_sources(chart)

    assert any("donor" in violation for violation in violations)
    assert any("envFrom" in violation for violation in violations)
    assert any("extraEnv" in violation for violation in violations)
    assert any("initContainers" in violation for violation in violations)
    assert any("CRD" in violation for violation in violations)
    assert any("path" in violation and "fyraliscore" in violation for violation in violations)


def test_migration_hash_lock_rejects_changed_inventory(tmp_path: Path) -> None:
    lock = tmp_path / "migrations.sha256"
    lock.write_text("0" * 64 + "  manifest.json\n")

    violations = check_migration_hash_lock(ROOT / "migrations", lock)
    assert violations
    assert any("hash lock" in violation for violation in violations)


def test_manifest_artifact_digests_are_cross_checked(tmp_path: Path) -> None:
    wheel = tmp_path / "fyralis-0.1.0-py3-none-any.whl"
    sbom = tmp_path / "sbom.cdx.json"
    scan = tmp_path / "grype-report.json"
    wheel.write_bytes(b"wheel")
    sbom.write_bytes(_sbom_bytes())
    scan.write_text(
        json.dumps(
            {
                "descriptor": {
                    "db": {
                        "status": {
                            "built": "2026-09-03T00:00:00Z",
                            "valid": True,
                        }
                    }
                },
                "matches": [],
            }
        )
    )

    manifest = build_release_manifest(
        source_revision="a" * 40,
        source_tree_digest="b" * 64,
        uv_lock_digest="c" * 64,
        wheel_filename=wheel.name,
        wheel_digest=_sha256(wheel),
        image_digest="sha256:" + "d" * 64,
        sbom_digest=_sha256(sbom),
        scan_report_digest=_sha256(scan),
        scan_database_built_at="2026-09-03T00:00:00Z",
    )

    assert (
        check_manifest_artifacts(
            manifest,
            wheel=wheel,
            sbom=sbom,
            scan_report=scan,
            now=datetime(2026, 9, 3, 12, 0, tzinfo=UTC),
        )
        == []
    )
    wheel.write_bytes(b"different")
    assert check_manifest_artifacts(
        manifest,
        wheel=wheel,
        sbom=sbom,
        scan_report=scan,
        now=datetime(2026, 9, 3, 12, 0, tzinfo=UTC),
    ) == ["wheel bytes do not match the release manifest"]


def test_manifest_artifact_check_rejects_blocked_scan_findings(tmp_path: Path) -> None:
    wheel = tmp_path / "fyralis-0.1.0-py3-none-any.whl"
    sbom = tmp_path / "sbom.cdx.json"
    scan = tmp_path / "grype-report.json"
    wheel.write_bytes(b"wheel")
    sbom.write_bytes(_sbom_bytes())
    scan.write_text(
        json.dumps(
            {
                "descriptor": {
                    "db": {
                        "status": {
                            "built": "2026-09-03T00:00:00Z",
                            "valid": True,
                        }
                    }
                },
                "matches": [{"vulnerability": {"id": "CVE-BLOCKED", "severity": "Critical"}}],
            }
        )
    )
    manifest = build_release_manifest(
        source_revision="a" * 40,
        source_tree_digest="b" * 64,
        uv_lock_digest="c" * 64,
        wheel_filename=wheel.name,
        wheel_digest=_sha256(wheel),
        image_digest="sha256:" + "d" * 64,
        sbom_digest=_sha256(sbom),
        scan_report_digest=_sha256(scan),
        scan_database_built_at="2026-09-03T00:00:00Z",
    )

    violations = check_manifest_artifacts(
        manifest,
        wheel=wheel,
        sbom=sbom,
        scan_report=scan,
        now=datetime(2026, 9, 3, 12, 0, tzinfo=UTC),
    )
    assert violations == ["scan report contains 1 blocked High/Critical finding(s)"]


def test_dependency_guard_rejects_donor_and_non_root_local_sources(tmp_path: Path) -> None:
    pyproject = tmp_path / "pyproject.toml"
    lock = tmp_path / "uv.lock"
    pyproject.write_text('[project]\nname="sample"\nversion="1"\ndependencies=["fyraliscore"]\n')
    lock.write_text(
        'version=1\n[[package]]\nname="dependency"\nversion="1"\n'
        'source={ editable="../fyraliscore" }\n'
    )

    violations = check_dependency_sources(pyproject, lock)
    assert any("fyraliscore" in violation for violation in violations)
    assert any("non-root editable/path dependency" in violation for violation in violations)


def test_dependency_guard_checks_build_and_optional_declarations(tmp_path: Path) -> None:
    pyproject = tmp_path / "pyproject.toml"
    lock = tmp_path / "uv.lock"
    pyproject.write_text(
        '[build-system]\nrequires=["fyraliscore"]\n'
        '[project]\nname="sample"\nversion="1"\ndependencies=[]\n'
        '[project.optional-dependencies]\nunsafe=["services"]\n'
    )
    lock.write_text('version=1\n[[package]]\nname="sample"\nversion="1"\n')

    violations = check_dependency_sources(pyproject, lock)
    assert any("fyraliscore" in violation for violation in violations)
    assert any("services" in violation for violation in violations)


def test_archive_and_sbom_guards_reject_donor_components() -> None:
    assert check_archive_members(["fyralis/__init__.py", "fyralis/migrations/manifest.json"]) == []
    assert check_archive_members(["services/ingest.py", "fyraliscore/runtime.py"])
    assert check_archive_members(
        ["fyraliscore.py", "services.py", "fyralis/vendor/fyraliscore.py", "lib/shared.py"]
    )

    clean = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "components": [{"name": "fyralis", "version": "0.1.0"}, {"name": "pydantic"}],
    }
    donor = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "components": [
            {
                "name": "fyralis",
                "version": "0.1.0",
                "components": [{"name": "fyraliscore"}],
            }
        ],
    }
    assert check_sbom(clean) == []
    assert check_sbom(donor) == ["SBOM contains forbidden donor component: fyraliscore"]
    assert check_sbom({"components": []}) == ["SBOM must be CycloneDX 1.6 JSON"]
    assert check_sbom({"bomFormat": "CycloneDX", "specVersion": "1.6", "components": []}) == [
        "SBOM does not contain Fyralis 0.1.0"
    ]


def test_release_configuration_is_pinned_and_donor_free() -> None:
    assert (
        check_release_configuration(
            ROOT / "Dockerfile", ROOT / "deploy" / "release" / "policy.json"
        )
        == []
    )

    policy = json.loads((ROOT / "deploy" / "release" / "policy.json").read_text())
    dockerfile = (ROOT / "Dockerfile").read_text()
    from_lines = [
        line.removeprefix("FROM ").split(" AS ", 1)[0]
        for line in dockerfile.splitlines()
        if line.startswith("FROM ")
    ]
    assert from_lines == [
        policy["tools"]["uv"]["image"],
        policy["image"]["build_base"],
        policy["image"]["base"],
    ]
    assert "USER 65532:65532" in dockerfile
    assert "COPY .." not in dockerfile
    assert not dockerfile.startswith("# syntax=")
    assert "COPY src" not in dockerfile
    assert "COPY migrations" not in dockerfile
    assert "uv build" not in dockerfile
    assert "apk add" not in dockerfile
    assert "apt-get" not in dockerfile
    assert "tdnf install" not in dockerfile
    runtime_stage = dockerfile.split(f"FROM {policy['image']['base']} AS runtime\n", 1)[1]
    assert not any(line.startswith("RUN ") for line in runtime_stage.splitlines())
    assert "COPY wheel/requirements.txt" in dockerfile
    assert "COPY wheel/fyralis-*.whl" in dockerfile
    assert "COPY code-model /opt/fyralis/models/jina-code" in dockerfile
    assert "org.fyralis.wheel.digest" in dockerfile
    assert "sha256sum /wheel/fyralis-*.whl" in dockerfile

    assert (ROOT / ".dockerignore").read_text().splitlines() == [
        "**",
        "!Dockerfile",
        "!wheel/",
        "!wheel/**",
        "!code-model/",
        "!code-model/**",
    ]


@pytest.mark.parametrize(
    "instruction",
    [
        'RUN ["/usr/bin/python3", "--version"]',
        'run ["/usr/bin/python3", "--version"]',
        '  RuN ["/usr/bin/python3", "--version"]',
    ],
)
def test_release_configuration_rejects_a_runtime_build_command(
    tmp_path: Path, instruction: str
) -> None:
    dockerfile = tmp_path / "Dockerfile"
    dockerfile.write_text(
        (ROOT / "Dockerfile")
        .read_text()
        .replace(
            "ARG FYRALIS_VERSION\n",
            f"{instruction}\nARG FYRALIS_VERSION\n",
        ),
        encoding="utf-8",
    )
    (tmp_path / ".dockerignore").write_text(
        (ROOT / ".dockerignore").read_text(encoding="utf-8"), encoding="utf-8"
    )

    violations = check_release_configuration(
        dockerfile, ROOT / "deploy" / "release" / "policy.json"
    )

    assert "Dockerfile distroless runtime stage executes a build command" in violations


def test_release_configuration_rejects_runtime_package_installation(tmp_path: Path) -> None:
    dockerfile = tmp_path / "Dockerfile"
    dockerfile.write_text(
        (ROOT / "Dockerfile")
        .read_text()
        .replace(
            "ARG FYRALIS_VERSION\n",
            "run TDNF INSTALL -y curl\nARG FYRALIS_VERSION\n",
        ),
        encoding="utf-8",
    )
    (tmp_path / ".dockerignore").write_text(
        (ROOT / ".dockerignore").read_text(encoding="utf-8"), encoding="utf-8"
    )

    violations = check_release_configuration(
        dockerfile, ROOT / "deploy" / "release" / "policy.json"
    )

    assert "Dockerfile installs unapproved operating-system packages" in violations


def test_release_configuration_rejects_renamed_runtime_stage_with_run(tmp_path: Path) -> None:
    policy = json.loads((ROOT / "deploy" / "release" / "policy.json").read_text())
    runtime_marker = f"FROM {policy['image']['base']} AS runtime\n"
    dockerfile = tmp_path / "Dockerfile"
    dockerfile.write_text(
        (ROOT / "Dockerfile")
        .read_text()
        .replace(runtime_marker, runtime_marker.replace(" AS runtime", " AS final"))
        .replace(
            "ARG FYRALIS_VERSION\n",
            'RUN ["/usr/bin/python3", "--version"]\nARG FYRALIS_VERSION\n',
        ),
        encoding="utf-8",
    )
    (tmp_path / ".dockerignore").write_text(
        (ROOT / ".dockerignore").read_text(encoding="utf-8"), encoding="utf-8"
    )

    violations = check_release_configuration(
        dockerfile, ROOT / "deploy" / "release" / "policy.json"
    )

    assert "Dockerfile stage declarations do not exactly match the release policy" in violations
    assert "Dockerfile distroless runtime stage is missing" in violations


@pytest.mark.parametrize("change", ["mode", "condition", "image"])
def test_only_exact_existing_notion_state_initializer_is_allowed(tmp_path, change):
    chart = tmp_path / "chart"
    (chart / "templates").mkdir(parents=True)
    original = (ROOT / "deploy/helm/fyralis/templates/deployments.yaml").read_text()
    target = chart / "templates/deployments.yaml"
    target.write_text(original)
    assert check_deployment_sources(chart) == []
    if change == "mode":
        altered = original.replace("p.chmod(0o700)", "p.chmod(0o777)")
    elif change == "condition":
        altered = original.replace(
            'and (eq $role.name "webhook-api") $active $.Values.notionWebhookSetup.enabled',
            'and (eq $role.name "poll-backfill") $active $.Values.notionWebhookSetup.enabled',
        )
    else:
        altered = original.replace(
            "- name: notion-webhook-state\n          image:", "- name: unapproved\n          image:"
        )
    target.write_text(altered)
    assert any("initContainers" in error for error in check_deployment_sources(chart))
