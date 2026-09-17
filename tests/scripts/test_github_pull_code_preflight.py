import json
from pathlib import Path

from fyralis.app.github_pull_code_admission import (
    LocalGitHubPullCodeAdmissionStoreV1,
    github_pull_code_admission_identity_v1,
)
from fyralis.app.github_pull_code_runtime import GitHubPullCodeLocalRuntimeConfigV1
from scripts.run_github_pull_code_preflight import main
from tests.app.test_github_pull_file_query import _composition, _sealed
from tests.connectors.test_github_acquisition_runtime import authority


def _write_contract(path: Path, value: object) -> None:
    path.write_text(
        json.dumps(
            value.model_dump(mode="json"),  # type: ignore[attr-defined]
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    path.chmod(0o600)


def _preflight_files(tmp_path: Path, *, active: bool = True, enabled: bool = True):
    _, receipt = _sealed(tmp_path, include_additions=True)
    composition = _composition("a" * 40)
    composition_path = tmp_path / "composition.json"
    _write_contract(composition_path, composition)
    admission_root = tmp_path / "admissions"
    admission_root.mkdir(mode=0o700)
    admissions = LocalGitHubPullCodeAdmissionStoreV1(admission_root)
    identity = github_pull_code_admission_identity_v1(receipt, composition)
    admissions.decide(identity, active=active, expected_decision_generation=0)
    configuration = GitHubPullCodeLocalRuntimeConfigV1(
        enabled=enabled,
        custody_root=tmp_path / "capture-777" if enabled else None,
        admission_root=admission_root if enabled else None,
        composition_receipt_path=composition_path if enabled else None,
        repository_id=501 if enabled else None,
        pull_number=94 if enabled else None,
    )
    configuration_path = tmp_path / "runtime.json"
    authority_path = tmp_path / "authority.json"
    _write_contract(configuration_path, configuration)
    _write_contract(authority_path, authority())
    return configuration_path, authority_path, admissions, identity


def _run(configuration: Path, acquisition_authority: Path, *extra: str) -> int:
    return main(
        [
            "--configuration",
            str(configuration),
            "--acquisition-authority",
            str(acquisition_authority),
            *extra,
        ]
    )


def test_preflight_emits_only_canonical_bounded_admitted_health(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    configuration, acquisition_authority, _, identity = _preflight_files(tmp_path)

    assert _run(configuration, acquisition_authority, "--require-admitted") == 0

    captured = capsys.readouterr()
    assert captured.err == ""
    assert captured.out == (
        '{"admission_active":true,"decision_generation":1,"enabled":true,'
        '"retrieval_authority":"github_pr_file_generation_exact",'
        '"schema_version":"github-pull-code-runtime-health-v1",'
        '"status":"admitted"}\n'
    )
    assert str(tmp_path) not in captured.out
    assert identity.capture_digest not in captured.out
    assert identity.repository_commit_sha not in captured.out
    assert "vault://" not in captured.out


def test_preflight_reports_revoked_and_strict_gate_returns_nonzero(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    configuration, acquisition_authority, _, _ = _preflight_files(tmp_path, active=False)

    assert _run(configuration, acquisition_authority) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "revoked"

    assert _run(configuration, acquisition_authority, "--require-admitted") == 2
    captured = capsys.readouterr()
    assert json.loads(captured.out)["status"] == "revoked"
    assert captured.err == "GitHub pull-code preflight is not admitted\n"


def test_preflight_reports_disabled_without_opening_runtime_artifacts(
    tmp_path: Path, capsys
) -> None:  # type: ignore[no-untyped-def]
    configuration, acquisition_authority, _, _ = _preflight_files(tmp_path, enabled=False)

    assert _run(configuration, acquisition_authority) == 0

    assert json.loads(capsys.readouterr().out) == {
        "admission_active": False,
        "decision_generation": None,
        "enabled": False,
        "retrieval_authority": None,
        "schema_version": "github-pull-code-runtime-health-v1",
        "status": "disabled",
    }


def test_preflight_reports_unavailable_decision_without_leaking_artifact_data(
    tmp_path: Path, capsys
) -> None:  # type: ignore[no-untyped-def]
    configuration, acquisition_authority, admissions, identity = _preflight_files(tmp_path)
    decision = admissions.read(identity)
    decision_path = tmp_path / "admissions" / f"{decision.admission_id}.json"
    decision_path.write_text("{}", encoding="utf-8")

    assert _run(configuration, acquisition_authority) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "GitHub pull-code preflight failed safely\n"
    assert str(tmp_path) not in captured.err
    assert identity.capture_digest not in captured.err


def test_preflight_rejects_noncanonical_or_public_input_without_leaking_contents(
    tmp_path: Path, capsys
) -> None:  # type: ignore[no-untyped-def]
    configuration, acquisition_authority, _, _ = _preflight_files(tmp_path)
    marker = "DO-NOT-LOG-THIS-MARKER"
    acquisition_authority.write_text(
        json.dumps({**authority().model_dump(mode="json"), "unknown": marker}),
        encoding="utf-8",
    )

    assert _run(configuration, acquisition_authority) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "GitHub pull-code preflight failed safely\n"
    assert marker not in captured.err

    _write_contract(acquisition_authority, authority())
    configuration.chmod(0o644)
    assert _run(configuration, acquisition_authority) == 1
    captured = capsys.readouterr()
    assert captured.err == "GitHub pull-code preflight failed safely\n"
