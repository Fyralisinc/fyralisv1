import hashlib
import json
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

import scripts.build_release as release_builder
from fyralis.app.commands import RuntimeRole, role_inspection
from fyralis.app.database_access import database_access_policy_digest
from fyralis.app.migrations import load_migration_bundle
from fyralis.app.release import (
    APPROVED_COMMANDS,
    blocking_vulnerabilities,
    build_release_manifest,
    load_release_policy,
    validate_grype_database_age,
)
from scripts.build_release import (
    _prepare_image_context,
    _prove_role_commands,
    cosign_verify_command,
    source_tree_digest,
    validate_build_tool_versions,
    validate_candidate_artifacts,
    validate_runtime_inspection,
)

ROOT = Path(__file__).resolve().parents[2]


def test_release_candidate_never_allows_dirty_source(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        release_builder,
        "_source_snapshot",
        lambda _root: ("a" * 40, " M source.py\n", "b" * 64),
    )

    with pytest.raises(RuntimeError, match="clean Git tree"):
        release_builder.build_release_candidate(tmp_path / "release")


def test_finalization_rejects_artifacts_changed_after_validation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    wheel = tmp_path / "fyralis-0.1.0-py3-none-any.whl"
    sbom = tmp_path / "sbom.cdx.json"
    scan = tmp_path / "grype-report.json"
    wheel.write_bytes(b"wheel")
    sbom.write_text(
        json.dumps(
            {
                "bomFormat": "CycloneDX",
                "specVersion": "1.6",
                "components": [{"name": "fyralis", "version": "0.1.0"}],
            }
        ),
        encoding="utf-8",
    )
    built = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    scan.write_text(
        json.dumps(
            {
                "descriptor": {"db": {"status": {"built": built, "valid": True}}},
                "matches": [],
            }
        ),
        encoding="utf-8",
    )
    manifest = build_release_manifest(
        source_revision="a" * 40,
        source_tree_digest="b" * 64,
        uv_lock_digest="c" * 64,
        wheel_filename=wheel.name,
        wheel_digest=hashlib.sha256(wheel.read_bytes()).hexdigest(),
        image_digest="sha256:" + "d" * 64,
        sbom_digest=hashlib.sha256(sbom.read_bytes()).hexdigest(),
        scan_report_digest=hashlib.sha256(scan.read_bytes()).hexdigest(),
        scan_database_built_at=built,
    )

    original_read_bytes = Path.read_bytes
    original_read_text = Path.read_text
    read_counts = {wheel: 0, sbom: 0, scan: 0}

    def counted_read_bytes(path: Path) -> bytes:
        if path in read_counts:
            read_counts[path] += 1
        return original_read_bytes(path)

    def reject_separate_text_read(
        path: Path, encoding: str | None = None, errors: str | None = None
    ) -> str:
        if path in {sbom, scan}:
            raise AssertionError("artifact semantics must use the captured digest bytes")
        return original_read_text(path, encoding=encoding, errors=errors)

    monkeypatch.setattr(Path, "read_bytes", counted_read_bytes)
    monkeypatch.setattr(Path, "read_text", reject_separate_text_read)

    validate_candidate_artifacts(manifest, wheel=wheel, sbom=sbom, scan_report=scan)
    assert read_counts == {wheel: 1, sbom: 1, scan: 1}
    scan.write_text("{}", encoding="utf-8")

    with pytest.raises(RuntimeError, match="release artifact validation failed"):
        validate_candidate_artifacts(manifest, wheel=wheel, sbom=sbom, scan_report=scan)


def test_source_tree_digest_is_ordered_and_content_sensitive(tmp_path: Path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.write_bytes(b"one")
    second.write_bytes(b"two")

    digest = source_tree_digest(tmp_path, [second, first])
    assert digest == source_tree_digest(tmp_path, [first, second])
    second.write_bytes(b"changed")
    assert source_tree_digest(tmp_path, [first, second]) != digest


def test_source_tree_digest_has_unambiguous_record_framing(tmp_path: Path) -> None:
    first_tree = tmp_path / "first-tree"
    second_tree = tmp_path / "second-tree"
    first_tree.mkdir()
    second_tree.mkdir()
    (first_tree / "a").write_bytes(b"\x00b\x00c")
    (second_tree / "a").write_bytes(b"")
    (second_tree / "b").write_bytes(b"c")

    assert source_tree_digest(first_tree, [first_tree / "a"]) != source_tree_digest(
        second_tree,
        [second_tree / "a", second_tree / "b"],
    )


def test_build_tool_versions_must_match_release_policy() -> None:
    validate_build_tool_versions(
        uv_version="uv 0.12.9 (x86_64-unknown-linux-gnu)",
        hatchling_version="1.32.0",
        expected_uv="0.12.9",
        expected_hatchling="1.32.0",
    )

    with pytest.raises(RuntimeError, match="uv runtime version"):
        validate_build_tool_versions(
            uv_version="uv 0.13.0",
            hatchling_version="1.32.0",
            expected_uv="0.12.9",
            expected_hatchling="1.32.0",
        )
    with pytest.raises(RuntimeError, match="Hatchling runtime version"):
        validate_build_tool_versions(
            uv_version="uv 0.12.9",
            hatchling_version="1.31.0",
            expected_uv="0.12.9",
            expected_hatchling="1.32.0",
        )


def test_built_runtime_inspection_must_match_the_release_policy() -> None:
    policy = load_release_policy(ROOT / "deploy" / "release" / "policy.json")
    inspection = {
        "schema_version": "fyralis-release-inspection-v2",
        "version": "0.1.0",
        "python_runtime": "3.12.16",
        "target_python": "3.12.16",
        "target_platform": "linux/amd64",
        "image_repository": "ghcr.io/fyralisinc/fyralis",
        "commands": list(APPROVED_COMMANDS),
        "migration_count": 246,
        "migration_set_digest": load_migration_bundle().migration_set_digest,
        "release_policy_digest": hashlib.sha256(
            (ROOT / "deploy" / "release" / "policy.json").read_bytes()
        ).hexdigest(),
        "database_access_policy_digest": database_access_policy_digest(),
    }

    validate_runtime_inspection(inspection, policy=policy)

    for field, mismatch in (
        ("python_runtime", "3.12.13"),
        ("target_python", "3.13.0"),
        ("target_platform", "linux/arm64"),
        ("image_repository", "example.invalid/fyralis"),
        ("commands", ["fyralis worker"]),
    ):
        changed = dict(inspection)
        changed[field] = mismatch
        with pytest.raises(RuntimeError, match="runtime inspection"):
            validate_runtime_inspection(changed, policy=policy)


def test_built_image_exercises_every_role_command_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observed: list[list[str]] = []

    def run(command: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
        observed.append(command)
        if command[-2:] == ["roles", "inspect"]:
            return subprocess.CompletedProcess(
                command,
                0,
                stdout=json.dumps(role_inspection()),
                stderr="",
            )
        role = command[-2]
        if command[-1] == "live":
            value = {
                "schema_version": "fyralis-role-probe-v1",
                "role": role,
                "kind": "live",
                "ok": True,
                "status": "configured",
            }
            return subprocess.CompletedProcess(command, 0, stdout=json.dumps(value), stderr="")
        if command[-1] == "ready":
            value = {
                "schema_version": "fyralis-role-probe-v1",
                "role": role,
                "kind": "ready",
                "ok": False,
                "status": "disabled",
            }
            return subprocess.CompletedProcess(command, 1, stdout=json.dumps(value), stderr="")
        return subprocess.CompletedProcess(
            command,
            78,
            stdout="",
            stderr=f"role '{command[-1]}' is disabled\n",
        )

    monkeypatch.setattr(release_builder, "_run", run)

    _prove_role_commands("fyralis:test")

    assert len(observed) == 1 + 3 * len(RuntimeRole)
    for role in RuntimeRole:
        assert any(command[-4:] == ["role", "probe", role.value, "live"] for command in observed)
        assert any(command[-4:] == ["role", "probe", role.value, "ready"] for command in observed)
        assert any(command[-3:] == ["role", "run", role.value] for command in observed)


def test_migration_readiness_probes_the_named_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observed: list[tuple[list[str], bool]] = []

    def run(command: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
        observed.append((command, check))
        return subprocess.CompletedProcess(command, 0, stdout="1\n", stderr="")

    monkeypatch.setattr(release_builder, "_run", run)

    assert release_builder._migration_database_is_ready("database-container", "fyralis_release")
    assert observed == [
        (
            [
                "docker",
                "exec",
                "database-container",
                "psql",
                "-h",
                "127.0.0.1",
                "-At",
                "-U",
                "postgres",
                "-d",
                "fyralis_release",
                "-c",
                "SELECT 1",
            ],
            False,
        )
    ]


def test_scan_retries_only_when_grype_produces_no_report(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    built = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    report = json.dumps(
        {
            "descriptor": {"db": {"status": {"built": built, "valid": True}}},
            "matches": [],
        }
    )
    results = iter(
        (
            subprocess.CompletedProcess(["docker"], 1, stdout="", stderr="network failure 1"),
            subprocess.CompletedProcess(["docker"], 1, stdout="", stderr="network failure 2"),
            subprocess.CompletedProcess(["docker"], 0, stdout=report, stderr=""),
        )
    )
    calls = 0

    def run(command: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
        nonlocal calls
        assert check is False
        calls += 1
        return next(results)

    monkeypatch.setattr(release_builder, "_run", run)
    monkeypatch.setattr(release_builder.time, "sleep", lambda _seconds: None)
    sbom = tmp_path / "sbom.cdx.json"
    sbom.write_text("{}", encoding="utf-8")

    path, value, database_built_at = release_builder._scan_sbom(
        tmp_path,
        sbom,
        policy=load_release_policy(ROOT / "deploy" / "release" / "policy.json"),
    )

    assert calls == 3
    assert json.loads(path.read_text(encoding="utf-8")) == value
    assert database_built_at == built


def test_scan_does_not_retry_a_reported_policy_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    built = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    report = json.dumps(
        {
            "descriptor": {"db": {"status": {"built": built, "valid": True}}},
            "matches": [{"vulnerability": {"id": "CVE-BLOCKED", "severity": "High"}}],
        }
    )
    calls = 0

    def run(command: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
        nonlocal calls
        assert check is False
        calls += 1
        return subprocess.CompletedProcess(command, 1, stdout=report, stderr="policy failure")

    monkeypatch.setattr(release_builder, "_run", run)
    monkeypatch.setattr(
        release_builder.time,
        "sleep",
        lambda _seconds: pytest.fail("reported scan failures must not be retried"),
    )
    sbom = tmp_path / "sbom.cdx.json"
    sbom.write_text("{}", encoding="utf-8")

    with pytest.raises(RuntimeError, match="vulnerability policy blocked"):
        release_builder._scan_sbom(
            tmp_path,
            sbom,
            policy=load_release_policy(ROOT / "deploy" / "release" / "policy.json"),
        )

    assert calls == 1


def test_scan_does_not_retry_a_reported_tool_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    built = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    report = json.dumps(
        {
            "descriptor": {"db": {"status": {"built": built, "valid": True}}},
            "matches": [],
        }
    )
    calls = 0

    def run(command: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
        nonlocal calls
        assert check is False
        calls += 1
        return subprocess.CompletedProcess(command, 1, stdout=report, stderr="tool failure")

    monkeypatch.setattr(release_builder, "_run", run)
    monkeypatch.setattr(
        release_builder.time,
        "sleep",
        lambda _seconds: pytest.fail("reported scan failures must not be retried"),
    )
    sbom = tmp_path / "sbom.cdx.json"
    sbom.write_text("{}", encoding="utf-8")

    with pytest.raises(RuntimeError, match="Grype failed without a policy finding: tool failure"):
        release_builder._scan_sbom(
            tmp_path,
            sbom,
            policy=load_release_policy(ROOT / "deploy" / "release" / "policy.json"),
        )

    assert calls == 1


def test_scan_fails_closed_after_bounded_no_report_retries(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls = 0
    delays: list[int] = []

    def run(command: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
        nonlocal calls
        assert check is False
        calls += 1
        return subprocess.CompletedProcess(
            command,
            1,
            stdout="",
            stderr=f"network failure {calls}",
        )

    monkeypatch.setattr(release_builder, "_run", run)
    monkeypatch.setattr(release_builder.time, "sleep", delays.append)
    sbom = tmp_path / "sbom.cdx.json"
    sbom.write_text("{}", encoding="utf-8")

    with pytest.raises(RuntimeError, match="Grype produced no JSON report: network failure 3"):
        release_builder._scan_sbom(
            tmp_path,
            sbom,
            policy=load_release_policy(ROOT / "deploy" / "release" / "policy.json"),
        )

    assert calls == 3
    assert delays == [1, 1]
    assert not (tmp_path / "grype-report.json").exists()


def test_image_context_accepts_an_existing_empty_temporary_directory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wheel = tmp_path / "fyralis-0.1.0-py3-none-any.whl"
    requirements = tmp_path / "requirements.txt"
    wheel.write_bytes(b"wheel")
    requirements.write_bytes(b"requirements")
    model = tmp_path / "pinned-model"
    model.mkdir()
    (model / "model.onnx").write_bytes(b"fixture model")
    monkeypatch.setattr(
        release_builder,
        "PINNED_JINA_CODE_MODEL_FILES_V1",
        {
            "model.onnx": hashlib.sha256(b"fixture model").hexdigest(),
        },
    )
    destination = tmp_path / "context"
    destination.mkdir()

    context = _prepare_image_context(
        destination,
        wheel,
        requirements,
        wheel_digest=hashlib.sha256(wheel.read_bytes()).hexdigest(),
        requirements_digest=hashlib.sha256(requirements.read_bytes()).hexdigest(),
        code_model_root=model,
    )

    assert {
        path.relative_to(context).as_posix() for path in context.rglob("*") if path.is_file()
    } == {
        ".dockerignore",
        "Dockerfile",
        "wheel/fyralis-0.1.0-py3-none-any.whl",
        "wheel/requirements.txt",
        "code-model/model.onnx",
    }


def test_grype_policy_blocks_fixed_and_unfixed_high_or_critical() -> None:
    report = {
        "matches": [
            {
                "vulnerability": {
                    "id": "CVE-HIGH-FIXED",
                    "severity": "High",
                    "fix": {"versions": ["2"]},
                }
            },
            {
                "vulnerability": {
                    "id": "CVE-HIGH-UNFIXED",
                    "severity": "High",
                    "fix": {"versions": []},
                }
            },
            {"vulnerability": {"id": "CVE-CRITICAL", "severity": "Critical"}},
            {"vulnerability": {"id": "CVE-MEDIUM", "severity": "Medium"}},
        ]
    }

    assert blocking_vulnerabilities(report, severities={"High", "Critical"}) == {
        "CVE-CRITICAL",
        "CVE-HIGH-FIXED",
        "CVE-HIGH-UNFIXED",
    }


def test_grype_database_must_be_recent_and_not_from_the_future() -> None:
    now = datetime(2026, 9, 3, 12, 0, tzinfo=UTC)
    report = {"descriptor": {"db": {"status": {"built": "2026-09-03T00:00:00Z", "valid": True}}}}
    assert validate_grype_database_age(report, now=now, maximum_age=timedelta(hours=24)) == (
        "2026-09-03T00:00:00Z"
    )

    stale = {"descriptor": {"db": {"status": {"built": "2026-09-02T11:59:59Z", "valid": True}}}}
    with pytest.raises(ValueError, match="older than"):
        validate_grype_database_age(stale, now=now, maximum_age=timedelta(hours=24))

    future = {"descriptor": {"db": {"status": {"built": "2026-09-03T12:05:01Z", "valid": True}}}}
    with pytest.raises(ValueError, match="future"):
        validate_grype_database_age(future, now=now, maximum_age=timedelta(hours=24))


def test_grype_database_must_report_valid_status() -> None:
    report = {"descriptor": {"db": {"status": {"built": "2026-09-03T00:00:00Z", "valid": False}}}}

    with pytest.raises(ValueError, match="not valid"):
        validate_grype_database_age(
            report,
            now=datetime(2026, 9, 3, 12, 0, tzinfo=UTC),
            maximum_age=timedelta(hours=24),
        )


def test_cosign_verification_is_digest_only_and_identity_pinned() -> None:
    command = cosign_verify_command(
        image="ghcr.io/fyralisinc/fyralis@sha256:" + "a" * 64,
        policy_path=ROOT / "deploy" / "release" / "policy.json",
    )

    assert command[-1] == "ghcr.io/fyralisinc/fyralis@sha256:" + "a" * 64
    assert "--certificate-oidc-issuer" in command
    assert "--certificate-identity-regexp" in command
    assert not any("0.1.0" in item for item in command)


@pytest.mark.parametrize("fault", ["tampered", "symlink", "missing"])
def test_release_context_rejects_invalid_model_before_image_build(tmp_path, monkeypatch, fault):
    model = tmp_path / "model"
    model.mkdir()
    expected = b"pinned fixture"
    monkeypatch.setattr(
        release_builder,
        "PINNED_JINA_CODE_MODEL_FILES_V1",
        {
            "model.onnx": hashlib.sha256(expected).hexdigest(),
        },
    )
    if fault == "tampered":
        (model / "model.onnx").write_bytes(b"wrong")
    elif fault == "symlink":
        (tmp_path / "outside").write_bytes(expected)
        (model / "model.onnx").symlink_to(tmp_path / "outside")
    wheel = tmp_path / "fyralis-0.1.0-py3-none-any.whl"
    wheel.write_bytes(b"wheel")
    requirements = tmp_path / "requirements.txt"
    requirements.write_bytes(b"locked")
    with pytest.raises(RuntimeError, match="code model file"):
        _prepare_image_context(
            tmp_path / "context",
            wheel,
            requirements,
            wheel_digest=hashlib.sha256(wheel.read_bytes()).hexdigest(),
            requirements_digest=hashlib.sha256(requirements.read_bytes()).hexdigest(),
            code_model_root=model,
        )


def test_pinned_model_fetch_correction_is_atomic_and_restart_reuses_verified_files(
    tmp_path, monkeypatch
):
    from io import BytesIO

    import scripts.fetch_pinned_code_model as fetcher

    content = b"bounded public artifact fixture"
    monkeypatch.setattr(
        fetcher,
        "PINNED_JINA_CODE_MODEL_FILES_V1",
        {
            "onnx/model.onnx": hashlib.sha256(content).hexdigest(),
        },
    )
    root = tmp_path / "model"
    calls = []

    def corrupt(uri, **kwargs):
        calls.append(uri)
        return BytesIO(b"bad")

    with pytest.raises(ValueError, match="not pinned"):
        fetcher.fetch_pinned_code_model(root, opener=corrupt)
    assert not list(root.rglob("*.onnx")) and not list(root.rglob(".model-*"))

    def corrected(uri, **kwargs):
        calls.append(uri)
        return BytesIO(content)

    receipt = fetcher.fetch_pinned_code_model(root, opener=corrected)
    assert receipt["files"]["onnx/model.onnx"]["sha256"] == hashlib.sha256(content).hexdigest()

    def no_network(*a, **k):
        raise AssertionError("verified restart must reuse the artifact")

    assert fetcher.fetch_pinned_code_model(root, opener=no_network) == receipt
    assert all("/resolve/516f4baf13dec4ddddda8631e019b5737c8bc250/" in uri for uri in calls)
