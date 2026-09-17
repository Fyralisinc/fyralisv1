import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from fyralis.connectors import NormalizationOutputKindV1
from fyralis.connectors.github import GitHubCollectionV1
from scripts import run_github_company_trial
from tests.connectors.test_github_normalization_adapter import normalized, outcome, page


def _write_bundle(root: Path, *, commit: str = "a" * 40) -> tuple[Path, int]:
    outputs = normalized(
        root / "capture-source",
        (
            outcome(page("work_items.json", GitHubCollectionV1.WORK_ITEMS)),
            outcome(page("review_comments.json", GitHubCollectionV1.REVIEW_COMMENTS)),
        ),
    )
    normalized_root = root / "normalized"
    normalized_root.mkdir(parents=True)
    normalized_root.chmod(0o700)
    digests: list[str] = []
    for output in outputs:
        digest = hashlib.sha256(output.payload).hexdigest()
        (normalized_root / f"{digest}.json").write_bytes(output.payload)
        (normalized_root / f"{digest}.json").chmod(0o600)
        digests.append(digest)
    receipt = {
        "schema_version": "github-live-qualification-v1",
        "authority": {
            "tenant_id": "tenant-synthetic",
            "source_instance_id": "github:synthetic",
            "connector_installation_id": "installation-synthetic",
            "installation_generation": 7,
            "github_app_id": 2001,
            "provider_installation_id": 3001,
            "provider_account_id": 7001,
            "provider_account_type": "organization",
            "repository_ids": [501],
            "permissions": ["contents", "issues", "metadata", "pull_requests"],
        },
        "repository": {
            "repository_id": 501,
            "full_name": "synthetic/atlas",
            "private": True,
            "archived": False,
            "default_branch": "main",
            "commit_sha": commit,
            "blob_count": 3,
            "tree_count": 1,
            "tree_truncated": False,
            "gitlink_count": 0,
        },
        "normalized_count": len(outputs),
        "normalized_digests": sorted(digests),
        "claims": {
            "github_write": False,
            "model_egress": False,
            "think_activation": False,
            "database_write": False,
            "production_qualified": False,
        },
    }
    receipt_path = root / "qualification-receipt.json"
    receipt_path.write_text(json.dumps(receipt, sort_keys=True), encoding="utf-8")
    receipt_path.chmod(0o600)
    return receipt_path, len(outputs)


def _repository(root: Path) -> str:
    root.mkdir()
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(
        ["git", "-C", str(root), "config", "user.email", "test@example.invalid"], check=True
    )
    subprocess.run(["git", "-C", str(root), "config", "user.name", "Synthetic Test"], check=True)
    (root / "main.go").write_text("package main\nfunc main() {}\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "add", "main.go"], check=True)
    subprocess.run(["git", "-C", str(root), "commit", "-qm", "synthetic"], check=True)
    return subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def test_load_bundle_reconstructs_exact_authority_and_outputs(tmp_path: Path) -> None:
    receipt, count = _write_bundle(tmp_path)

    bundle = run_github_company_trial.load_qualification_bundle(receipt.parent)

    assert bundle.repository_id == 501
    assert bundle.commit_sha == "a" * 40
    assert bundle.authority.installation.tenant_id == "tenant-synthetic"
    assert len(bundle.outputs) == count
    assert all(
        item.kind is NormalizationOutputKindV1.NORMALIZED_ENVELOPE for item in bundle.outputs
    )


def test_load_bundle_rejects_extra_or_changed_normalized_artifacts(tmp_path: Path) -> None:
    receipt, _ = _write_bundle(tmp_path)
    normalized_root = receipt.parent / "normalized"
    (normalized_root / f"{'f' * 64}.json").write_bytes(b"{}")

    with pytest.raises(ValueError, match="unexpected normalized artifacts"):
        run_github_company_trial.load_qualification_bundle(receipt.parent)

    (normalized_root / f"{'f' * 64}.json").unlink()
    artifact = next(normalized_root.glob("*.json"))
    artifact.write_bytes(b"changed")
    with pytest.raises(ValueError, match="digest"):
        run_github_company_trial.load_qualification_bundle(receipt.parent)


def test_checkout_must_be_exact_clean_commit(tmp_path: Path) -> None:
    repository = tmp_path / "repository"
    commit = _repository(repository)

    assert run_github_company_trial.verify_exact_checkout(repository, commit) == commit

    (repository / "main.go").write_text('package main\nfunc main() { panic("changed") }\n')
    with pytest.raises(ValueError, match="clean checkout"):
        run_github_company_trial.verify_exact_checkout(repository, commit)


def test_checkout_rejects_wrong_commit_and_untracked_files(tmp_path: Path) -> None:
    repository = tmp_path / "repository"
    commit = _repository(repository)

    with pytest.raises(ValueError, match="exact qualified commit"):
        run_github_company_trial.verify_exact_checkout(repository, "b" * 40)

    (repository / "untracked.rs").write_text("pub fn untracked() {}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="clean checkout"):
        run_github_company_trial.verify_exact_checkout(repository, commit)


def test_cli_requires_explicit_live_model_acknowledgments() -> None:
    parser = run_github_company_trial.build_parser()
    args = parser.parse_args(
        [
            "think-live-codex",
            "--qualification-root",
            "/tmp/qualification",
            "--database-url-env",
            "FYRALIS_TEST_DATABASE_URL",
            "--preflight-receipt",
            "/tmp/preflight.json",
            "--preflight-receipt-sha256",
            "a" * 64,
            "--composition-receipt",
            "/tmp/composition.json",
            "--composition-receipt-sha256",
            "b" * 64,
            "--code-context-journal",
            "/tmp/code-context.jsonl",
            "--evidence-only-control",
            "--output",
            "/tmp/live.json",
            "--acknowledge-physical-call-ceiling",
            "12",
        ]
    )

    assert args.acknowledge_external_model_data_egress is False
    assert args.acknowledge_physical_call_ceiling == 12
    assert args.evidence_only_control is True
    assert args.require_code_context is False

    required = parser.parse_args(
        [
            "think-live-codex",
            "--qualification-root",
            "/tmp/qualification",
            "--database-url-env",
            "FYRALIS_TEST_DATABASE_URL",
            "--preflight-receipt",
            "/tmp/preflight.json",
            "--preflight-receipt-sha256",
            "a" * 64,
            "--composition-receipt",
            "/tmp/composition.json",
            "--composition-receipt-sha256",
            "b" * 64,
            "--code-context-journal",
            "/tmp/code-context.jsonl",
            "--require-code-context",
            "--output",
            "/tmp/live.json",
            "--acknowledge-physical-call-ceiling",
            "12",
        ]
    )
    assert required.require_code_context is True
    assert required.evidence_only_control is False


def test_code_context_journal_is_private_and_append_only(tmp_path: Path) -> None:
    path = tmp_path / "private" / "code-context.jsonl"
    journal = run_github_company_trial._PrivateJsonlJournal(path)

    journal.append({"schema_version": "receipt-v1", "result_digest": "a" * 64})
    journal.append({"schema_version": "use-v1", "result_digest": "a" * 64})

    assert path.stat().st_mode & 0o777 == 0o600
    assert path.parent.stat().st_mode & 0o777 == 0o700
    assert [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] == [
        {"result_digest": "a" * 64, "schema_version": "receipt-v1"},
        {"result_digest": "a" * 64, "schema_version": "use-v1"},
    ]


def test_composition_receipt_requires_exact_external_digest(tmp_path: Path) -> None:
    path = tmp_path / "composition.json"
    path.write_text("{}", encoding="utf-8")
    path.chmod(0o600)

    with pytest.raises(ValueError, match="digest does not match"):
        run_github_company_trial._composition_receipt(path, "0" * 64)


def test_compose_preflight_and_scripted_think_run_as_one_operator_path(
    tmp_path: Path,
    postgres_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository = tmp_path / "repository"
    commit = _repository(repository)
    qualification = tmp_path / "qualification"
    qualification.mkdir()
    _write_bundle(qualification, commit=commit)
    output = tmp_path / "output"
    monkeypatch.setenv("FYRALIS_GITHUB_TEST_DATABASE_URL", postgres_database_url)

    assert (
        run_github_company_trial.main(
            [
                "compose",
                "--qualification-root",
                str(qualification),
                "--repository-root",
                str(repository),
                "--database-url-env",
                "FYRALIS_GITHUB_TEST_DATABASE_URL",
                "--output-directory",
                str(output),
                "--assimilation-batch-size",
                "2",
            ]
        )
        == 0
    )
    work = output / "work-import-receipt.json"
    work_digest = hashlib.sha256(work.read_bytes()).hexdigest()
    preflight = output / "think-preflight-receipt.json"
    assert (
        run_github_company_trial.main(
            [
                "think-preflight",
                "--qualification-root",
                str(qualification),
                "--database-url-env",
                "FYRALIS_GITHUB_TEST_DATABASE_URL",
                "--import-receipt",
                str(work),
                "--import-receipt-sha256",
                work_digest,
                "--output",
                str(preflight),
                "--batch-size",
                "2",
            ]
        )
        == 0
    )
    scripted = output / "think-scripted-receipt.json"
    assert (
        run_github_company_trial.main(
            [
                "think-scripted",
                "--qualification-root",
                str(qualification),
                "--database-url-env",
                "FYRALIS_GITHUB_TEST_DATABASE_URL",
                "--preflight-receipt",
                str(preflight),
                "--preflight-receipt-sha256",
                hashlib.sha256(preflight.read_bytes()).hexdigest(),
                "--output",
                str(scripted),
                "--batch-limit",
                "1",
            ]
        )
        == 0
    )
    composition = json.loads((output / "repository-composition-receipt.json").read_text())
    preflight_value = json.loads(preflight.read_text())
    think = json.loads(scripted.read_text())
    assert composition["code_tree_sitter_complete"] is True
    assert composition["work_ready_routes"] == composition["work_evidence_count"]
    assert (
        preflight_value["controls"]["semantic_config"]["prompt_version"]
        == "semantic-object-state-only-v52"
    )
    assert (
        preflight_value["controls"]["semantic_config"]["protocol_version"] == "capability-calls-v34"
    )
    assert think["completed_batches"] == 1
    assert think["physical_calls"] == 1
