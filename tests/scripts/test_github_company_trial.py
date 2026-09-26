import hashlib
import json
import os
import subprocess
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from fyralis.app.github_pull_overlay_composition import LocalGitExactCheckoutVerifierV1
from fyralis.code_index import (
    COCOINDEX_CHUNKING_POLICY_DIGEST_V1,
    COCOINDEX_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
    COCOINDEX_GRAMMAR_BUNDLE_DIGEST_V1,
    COCOINDEX_GRAMMAR_PROFILE_V1,
    JINA_CODE_MODEL_DIGEST_V1,
    JINA_CODE_MODEL_DIMENSIONS_V1,
)
from fyralis.connectors import NormalizationOutputKindV1
from fyralis.connectors.github import GitHubCollectionV1
from fyralis.foundation import HandleKind, PrincipalContext, PrincipalId
from fyralis.retrieval import ContextBundle, RetrievalSnapshot, make_run_handle
from fyralis.semantic_loop import (
    InlineCodeSearchToolNeedV2,
    InlineCodeSearchToolRequestV2,
    SemanticTurnRequest,
)
from scripts import run_github_company_trial
from tests.connectors.test_github_normalization_adapter import normalized, outcome, page


def _write_bundle(
    root: Path, *, commit: str = "a" * 40, repository_id: int = 501
) -> tuple[Path, int]:
    pages = (
        (
            outcome(
                page(
                    "work_items.json",
                    GitHubCollectionV1.WORK_ITEMS,
                    repository_id=repository_id,
                )
            ),
            outcome(
                page(
                    "review_comments.json",
                    GitHubCollectionV1.REVIEW_COMMENTS,
                    repository_id=repository_id,
                )
            ),
        )
        if repository_id == 501
        else (
            outcome(
                page(
                    "issue_comments.json",
                    GitHubCollectionV1.ISSUE_COMMENTS,
                    repository_id=repository_id,
                )
            ),
            outcome(
                page(
                    "pull_reviews.json",
                    GitHubCollectionV1.PULL_REVIEWS,
                    repository_id=repository_id,
                    parent_number=94,
                )
            ),
        )
    )
    outputs = normalized(
        root / "capture-source",
        pages,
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
            "repository_ids": [repository_id],
            "permissions": ["contents", "issues", "metadata", "pull_requests"],
        },
        "repository": {
            "repository_id": repository_id,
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


class _FakePinnedCodeEmbedder:
    """Deterministic test double for wiring; model quality is proved separately."""

    model_digest = JINA_CODE_MODEL_DIGEST_V1
    dimensions = JINA_CODE_MODEL_DIMENSIONS_V1

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
        vectors: list[tuple[float, ...]] = []
        for value in texts:
            vector = [0.0] * self.dimensions
            is_startup = "main" in value.casefold() or "startup behavior" in value.casefold()
            vector[0 if is_startup else 1] = 1.0
            vectors.append(tuple(vector))
        return tuple(vectors)


def test_load_bundle_reconstructs_exact_authority_and_outputs(tmp_path: Path) -> None:
    receipt, count = _write_bundle(tmp_path)

    bundle = run_github_company_trial.load_qualification_bundle(receipt.parent)

    assert bundle.repository_id == 501
    assert bundle.commit_sha == "a" * 40
    assert bundle.authority.installation.tenant_id == "tenant-synthetic"
    assert (
        bundle.identity.file_selection_policy_digest
        == COCOINDEX_CODE_FILE_SELECTION_POLICY_DIGEST_V1
    )
    assert bundle.identity.tree_sitter_grammar_bundle_digest == COCOINDEX_GRAMMAR_BUNDLE_DIGEST_V1
    assert bundle.identity.tree_sitter_grammars == COCOINDEX_GRAMMAR_PROFILE_V1
    assert bundle.identity.chunking_policy_digest == COCOINDEX_CHUNKING_POLICY_DIGEST_V1
    assert len(bundle.outputs) == count
    assert all(
        item.kind is NormalizationOutputKindV1.NORMALIZED_ENVELOPE for item in bundle.outputs
    )


def test_load_bundle_accepts_exact_zero_work_refresh(tmp_path: Path) -> None:
    receipt, _ = _write_bundle(tmp_path)
    value = json.loads(receipt.read_text(encoding="utf-8"))
    value["normalized_count"] = 0
    value["normalized_digests"] = []
    receipt.write_text(json.dumps(value, sort_keys=True), encoding="utf-8")
    for artifact in (tmp_path / "normalized").iterdir():
        artifact.unlink()

    bundle = run_github_company_trial.load_qualification_bundle(tmp_path)

    assert bundle.repository_id == 501
    assert bundle.commit_sha == "a" * 40
    assert bundle.outputs == ()


def test_open_pull_inventory_uses_only_consistent_normalized_current_state(tmp_path: Path) -> None:
    outputs = normalized(
        tmp_path / "capture",
        (outcome(page("work_items.json", GitHubCollectionV1.WORK_ITEMS)),),
    )

    def with_state(output, state: str):
        value = json.loads(output.payload)
        if value["payload"]["source_item_key"].startswith("pull-request/"):
            value["payload"]["attributes"] = [
                [key, state if key == "github_state" else item]
                for key, item in value["payload"]["attributes"]
            ]
        return output.model_copy(
            update={"payload": json.dumps(value, sort_keys=True, separators=(",", ":")).encode()}
        )

    open_outputs = tuple(with_state(output, "open") for output in outputs)
    assert run_github_company_trial._open_pull_inventory(open_outputs) == ((501, 94),)

    pull_indexes = [
        index
        for index, output in enumerate(open_outputs)
        if json.loads(output.payload)["payload"]["source_item_key"].startswith("pull-request/")
    ]
    conflicting = list(open_outputs)
    conflicting[pull_indexes[-1]] = with_state(conflicting[pull_indexes[-1]], "closed")
    with pytest.raises(ValueError, match="conflicting current states"):
        run_github_company_trial._open_pull_inventory(tuple(conflicting))


def test_combine_bundles_builds_one_exact_installation_authority(tmp_path: Path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    _write_bundle(first, repository_id=501)
    _write_bundle(second, repository_id=902)

    combined = run_github_company_trial.combine_qualification_bundles(
        (
            run_github_company_trial.load_qualification_bundle(first),
            run_github_company_trial.load_qualification_bundle(second),
        )
    )

    assert combined.repository_ids == (501, 902)
    assert combined.authority.allowed_repository_ids == (501, 902)
    assert combined.code_authority.allowed_repository_ids == (501, 902)
    assert len(combined.outputs) == 8

    changed = run_github_company_trial.load_qualification_bundle(second)
    changed_installation = changed.authority.installation.model_copy(
        update={"installation_generation": 8}
    )
    changed = replace(
        changed,
        authority=changed.authority.model_copy(update={"installation": changed_installation}),
    )
    with pytest.raises(ValueError, match="one installation authority"):
        run_github_company_trial.combine_qualification_bundles(
            (run_github_company_trial.load_qualification_bundle(first), changed)
        )


def test_compose_cli_accepts_paired_repeated_repositories() -> None:
    args = run_github_company_trial.build_parser().parse_args(
        [
            "compose",
            "--qualification-root",
            "/tmp/q-501",
            "--repository-root",
            "/tmp/r-501",
            "--qualification-root",
            "/tmp/q-902",
            "--repository-root",
            "/tmp/r-902",
            "--database-url-env",
            "FYRALIS_TEST_DATABASE_URL",
            "--output-directory",
            "/tmp/out",
            "--code-embedding-model-root",
            "/tmp/pinned-code-model",
        ]
    )

    assert args.qualification_root == [Path("/tmp/q-501"), Path("/tmp/q-902")]
    assert args.repository_root == [Path("/tmp/r-501"), Path("/tmp/r-902")]
    assert args.code_embedding_model_root == Path("/tmp/pinned-code-model")


def test_doctor_proves_exact_local_inputs_without_provider_or_model_calls(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repository = tmp_path / "repository"
    commit = _repository(repository)
    qualification = tmp_path / "qualification"
    qualification.mkdir()
    _write_bundle(qualification, commit=commit)

    class ReadOnlyDatabase:
        def __init__(self) -> None:
            bundle = run_github_company_trial.load_migration_bundle()
            self.rows = [
                (component.name, migration, bundle.file_digests[migration])
                for component in bundle.components
                for migration in component.migrations
            ]
            self.row = None

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def transaction(self):
            return self

        def execute(self, statement: str, parameters=None):
            if "pg_extension" in statement:
                self.row = ("0.8.6",)
            return self

        def fetchall(self):
            return self.rows

        def fetchone(self):
            return self.row

    database = ReadOnlyDatabase()
    monkeypatch.setenv("FYRALIS_GITHUB_TEST_DATABASE_URL", "postgresql://synthetic")
    monkeypatch.setattr(run_github_company_trial, "_connect", lambda _url: lambda: database)

    assert (
        run_github_company_trial.main(
            [
                "doctor",
                "--qualification-root",
                str(qualification),
                "--repository-root",
                str(repository),
                "--database-url-env",
                "FYRALIS_GITHUB_TEST_DATABASE_URL",
            ]
        )
        == 0
    )

    result = json.loads(capsys.readouterr().out)
    migration_set_digest = run_github_company_trial.load_migration_bundle().migration_set_digest
    assert result == {
        "database_ready": True,
        "external_model_calls": 0,
        "github_requests": 0,
        "installation_generation": 7,
        "migration_set_digest": migration_set_digest,
        "pgvector_version": "0.8.6",
        "repository_commits": {"501": commit},
        "repository_count": 1,
        "requested_code_search_mode": "lexical",
        "schema_version": "github-company-trial-doctor-v1",
        "source_instance_id": "github:synthetic",
        "status": "ready",
        "tenant_id": "tenant-synthetic",
    }


def test_doctor_fails_before_database_access_for_a_nonexact_checkout(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository = tmp_path / "repository"
    _repository(repository)
    qualification = tmp_path / "qualification"
    qualification.mkdir()
    _write_bundle(qualification, commit="a" * 40)
    connected = False

    def connect(_database_url: str):
        nonlocal connected
        connected = True
        raise AssertionError("doctor must validate the checkout before database access")

    monkeypatch.setenv("FYRALIS_GITHUB_TEST_DATABASE_URL", "postgresql://synthetic")
    monkeypatch.setattr(run_github_company_trial, "_connect", connect)

    assert (
        run_github_company_trial.main(
            [
                "doctor",
                "--qualification-root",
                str(qualification),
                "--repository-root",
                str(repository),
                "--database-url-env",
                "FYRALIS_GITHUB_TEST_DATABASE_URL",
            ]
        )
        == 78
    )
    assert connected is False


def test_background_compose_cli_requires_an_explicit_deadline() -> None:
    args = run_github_company_trial.build_parser().parse_args(
        [
            "compose-background",
            "--qualification-root",
            "/tmp/q-501",
            "--repository-root",
            "/tmp/r-501",
            "--database-url-env",
            "FYRALIS_TEST_DATABASE_URL",
            "--output-directory",
            "/tmp/out",
            "--code-embedding-model-root",
            "/tmp/pinned-code-model",
            "--job-directory",
            "/tmp/job",
            "--timeout-seconds",
            "7200",
        ]
    )

    assert args.command == "compose-background"
    assert args.timeout_seconds == 7200
    assert args.nice_increment == 10
    assert args.job_directory == Path("/tmp/job")

    with pytest.raises(SystemExit):
        run_github_company_trial.build_parser().parse_args(
            [
                "compose-background",
                "--qualification-root",
                "/tmp/q-501",
                "--repository-root",
                "/tmp/r-501",
                "--database-url-env",
                "FYRALIS_TEST_DATABASE_URL",
                "--output-directory",
                "/tmp/out",
                "--job-directory",
                "/tmp/job",
            ]
        )


def test_progressive_compose_publishes_lexical_before_launching_hybrid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    qualification = tmp_path / "qualification"
    repository = tmp_path / "repository"
    model = tmp_path / "model"
    for path in (qualification, repository, model):
        path.mkdir()
    lexical_output = tmp_path / "lexical"
    hybrid_output = tmp_path / "hybrid"
    job = tmp_path / "job"
    events: list[tuple[str, SimpleNamespace]] = []

    def compose(args: SimpleNamespace) -> None:
        events.append(("lexical", args))

    def launch(args: SimpleNamespace) -> run_github_company_trial.GitHubComposeJobStateV1:
        events.append(("hybrid", args))
        return run_github_company_trial._new_job_state(
            job_id="a" * 32,
            attempt=1,
            status="queued",
            worker_pid=123,
            worker_start_ticks=456,
        )

    monkeypatch.setattr(run_github_company_trial, "_compose", compose)
    monkeypatch.setattr(run_github_company_trial, "_launch_background_compose", launch)

    result = run_github_company_trial.main(
        [
            "compose-progressive-background",
            "--qualification-root",
            str(qualification),
            "--repository-root",
            str(repository),
            "--database-url-env",
            "FYRALIS_TEST_DATABASE_URL",
            "--lexical-output-directory",
            str(lexical_output),
            "--hybrid-output-directory",
            str(hybrid_output),
            "--code-embedding-model-root",
            str(model),
            "--job-directory",
            str(job),
            "--timeout-seconds",
            "7200",
        ]
    )

    assert result == 0
    assert [event for event, _ in events] == ["lexical", "hybrid"]
    lexical_args = events[0][1]
    hybrid_args = events[1][1]
    assert lexical_args.output_directory == lexical_output.resolve()
    assert lexical_args.code_embedding_model_root is None
    assert lexical_args.job_progress_file is None
    assert hybrid_args.output_directory == hybrid_output.resolve()
    assert hybrid_args.code_embedding_model_root == model
    assert hybrid_args.job_directory == job


def test_progressive_compose_rejects_shared_phase_output(tmp_path: Path) -> None:
    shared = tmp_path / "shared"
    result = run_github_company_trial.main(
        [
            "compose-progressive-background",
            "--qualification-root",
            str(tmp_path / "qualification"),
            "--repository-root",
            str(tmp_path / "repository"),
            "--database-url-env",
            "FYRALIS_TEST_DATABASE_URL",
            "--lexical-output-directory",
            str(shared),
            "--hybrid-output-directory",
            str(shared),
            "--code-embedding-model-root",
            str(tmp_path / "model"),
            "--job-directory",
            str(tmp_path / "job"),
            "--timeout-seconds",
            "7200",
        ]
    )

    assert result == 78


def test_progressive_compose_persists_usable_lexical_generation_before_queueing_hybrid(
    tmp_path: Path,
    postgres_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository = tmp_path / "repository"
    commit = _repository(repository)
    qualification = tmp_path / "qualification"
    qualification.mkdir()
    _write_bundle(qualification, commit=commit)
    model = tmp_path / "model"
    model.mkdir()
    lexical_output = tmp_path / "lexical"
    hybrid_output = tmp_path / "hybrid"
    job = tmp_path / "job"

    class Process:
        pid = 4321

    monkeypatch.setenv("FYRALIS_TEST_DATABASE_URL", postgres_database_url)
    monkeypatch.setattr(run_github_company_trial, "_spawn_job_worker", lambda _job: Process())
    monkeypatch.setattr(run_github_company_trial, "_process_start_ticks", lambda _pid: 9876)

    assert (
        run_github_company_trial.main(
            [
                "compose-progressive-background",
                "--qualification-root",
                str(qualification),
                "--repository-root",
                str(repository),
                "--database-url-env",
                "FYRALIS_TEST_DATABASE_URL",
                "--lexical-output-directory",
                str(lexical_output),
                "--hybrid-output-directory",
                str(hybrid_output),
                "--code-embedding-model-root",
                str(model),
                "--job-directory",
                str(job),
                "--timeout-seconds",
                "7200",
            ]
        )
        == 0
    )

    composition = run_github_company_trial.GitHubRepositoryCompositionReceiptV1.model_validate_json(
        (lexical_output / "repository-composition-receipt.json").read_bytes(), strict=True
    )
    request = run_github_company_trial.GitHubComposeJobRequestV1.model_validate_json(
        (job / "request.json").read_bytes(), strict=True
    )
    state = run_github_company_trial.GitHubComposeJobStateV1.model_validate_json(
        (job / "state.json").read_bytes(), strict=True
    )
    assert composition.repository_commit_sha == commit
    assert composition.code_embedding_enabled is False
    assert composition.code_embedding_complete is False
    assert composition.code_chunk_count > 0
    assert request.output_directory == str(hybrid_output.resolve())
    assert request.code_embedding_model_root == str(model.resolve())
    assert state.status == "queued"
    with run_github_company_trial._connect(postgres_database_url)() as connection:
        assert connection.execute(
            "SELECT current_generation_id FROM retrieval.code_repository_heads"
        ).fetchone() == (composition.code_generation_id,)
        assert connection.execute(
            "SELECT count(*) FROM retrieval.code_chunk_embeddings"
        ).fetchone() == (0,)


def test_background_job_request_is_closed_and_never_contains_database_secret() -> None:
    request = run_github_company_trial.GitHubComposeJobRequestV1(
        qualification_roots=("/tmp/q-501",),
        repository_roots=("/tmp/r-501",),
        database_url_environment="FYRALIS_TEST_DATABASE_URL",
        output_directory="/tmp/out",
        max_observations=20,
        max_evidence=30,
        assimilation_batch_size=10,
        code_embedding_model_root="/tmp/model",
        timeout_seconds=7200,
        nice_increment=10,
    )

    raw = request.model_dump_json()
    assert "postgresql://secret" not in raw
    assert "FYRALIS_TEST_DATABASE_URL" in raw
    with pytest.raises(ValueError, match="database URL environment"):
        run_github_company_trial.GitHubComposeJobRequestV1(
            **{
                **request.model_dump(mode="python"),
                "database_url_environment": "postgresql://secret",
            }
        )
    with pytest.raises(ValueError, match="Extra inputs"):
        run_github_company_trial.GitHubComposeJobRequestV1.model_validate(
            {**request.model_dump(mode="python"), "credential": "secret"}, strict=True
        )


def test_background_job_launch_persists_private_redacted_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    qualification = tmp_path / "qualification"
    repository = tmp_path / "repository"
    model = tmp_path / "model"
    output = tmp_path / "output"
    for path in (qualification, repository, model):
        path.mkdir()
    monkeypatch.setenv("FYRALIS_TEST_DATABASE_URL", "postgresql://secret")
    captured: dict[str, object] = {}

    class Process:
        pid = 4321

    def spawn(command: list[str], **kwargs: object) -> Process:
        captured["command"] = command
        captured["kwargs"] = kwargs
        return Process()

    monkeypatch.setattr(run_github_company_trial.subprocess, "Popen", spawn)
    monkeypatch.setattr(run_github_company_trial, "_process_start_ticks", lambda pid: 9876)
    job = tmp_path / "job"
    result = run_github_company_trial.main(
        [
            "compose-background",
            "--qualification-root",
            str(qualification),
            "--repository-root",
            str(repository),
            "--database-url-env",
            "FYRALIS_TEST_DATABASE_URL",
            "--output-directory",
            str(output),
            "--code-embedding-model-root",
            str(model),
            "--job-directory",
            str(job),
            "--timeout-seconds",
            "7200",
        ]
    )

    assert result == 0
    request_raw = (job / "request.json").read_text()
    state = run_github_company_trial.GitHubComposeJobStateV1.model_validate_json(
        (job / "state.json").read_bytes(), strict=True
    )
    assert "postgresql://secret" not in request_raw
    assert state.status == "queued"
    assert state.worker_pid == 4321
    assert state.worker_start_ticks == 9876
    assert state.attempt == 1
    assert job.stat().st_mode & 0o077 == 0
    assert (job / "request.json").stat().st_mode & 0o077 == 0
    assert (job / "state.json").stat().st_mode & 0o077 == 0
    command = captured["command"]
    assert isinstance(command, list)
    assert "postgresql://secret" not in " ".join(command)
    assert command[-2:] == ["--job-directory", str(job.resolve())]
    assert captured["kwargs"] == {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "start_new_session": True,
        "close_fds": True,
    }


def test_background_worker_runs_exact_compose_and_records_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = tmp_path / "job"
    job.mkdir(mode=0o700)
    request = run_github_company_trial.GitHubComposeJobRequestV1(
        qualification_roots=(str(tmp_path / "q"),),
        repository_roots=(str(tmp_path / "r"),),
        database_url_environment="FYRALIS_TEST_DATABASE_URL",
        output_directory=str(tmp_path / "out"),
        max_observations=20,
        max_evidence=30,
        assimilation_batch_size=10,
        code_embedding_model_root=str(tmp_path / "model"),
        timeout_seconds=7200,
        nice_increment=10,
    )
    run_github_company_trial._write_job_contract(job / "request.json", request, replace=False)
    run_github_company_trial._write_job_contract(
        job / "state.json",
        run_github_company_trial._new_job_state(
            job_id="a" * 32,
            attempt=1,
            status="queued",
            worker_pid=os.getpid(),
            worker_start_ticks=456,
        ),
        replace=False,
    )
    captured: dict[str, object] = {}

    class Process:
        pid = 8765

        def wait(self, timeout: int) -> int:
            captured["timeout"] = timeout
            return 0

    def spawn(command: list[str], **kwargs: object) -> Process:
        captured["command"] = command
        captured["kwargs"] = kwargs
        return Process()

    monkeypatch.setenv("FYRALIS_TEST_DATABASE_URL", "postgresql://secret")
    monkeypatch.setattr(run_github_company_trial.subprocess, "Popen", spawn)
    monkeypatch.setattr(run_github_company_trial, "_process_start_ticks", lambda pid: 456)
    monkeypatch.setattr(
        run_github_company_trial.os,
        "nice",
        lambda value: captured.setdefault("nice", value),
    )

    assert run_github_company_trial._run_compose_job_worker(job) == 0

    state = run_github_company_trial._load_job_state(job)
    assert state.status == "succeeded"
    assert state.child_pid is None
    assert state.finished_at is not None
    assert state.failure_kind is None
    assert captured["timeout"] == 7200
    assert captured["nice"] == 10
    command = captured["command"]
    assert isinstance(command, list)
    assert command[2] == "compose"
    assert "--qualification-root" in command
    assert "--code-embedding-model-root" in command
    progress_index = command.index("--job-progress-file")
    assert command[progress_index + 1] == str(job / "progress-1.json")
    assert captured["kwargs"] == {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "start_new_session": False,
        "close_fds": True,
    }


def test_background_status_fails_closed_when_worker_identity_is_gone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = tmp_path / "job"
    job.mkdir(mode=0o700)
    run_github_company_trial._write_job_contract(
        job / "state.json",
        run_github_company_trial._new_job_state(
            job_id="b" * 32,
            attempt=2,
            status="running",
            worker_pid=555,
            worker_start_ticks=111,
            child_pid=556,
            child_start_ticks=222,
        ),
        replace=False,
    )
    monkeypatch.setattr(run_github_company_trial, "_process_matches", lambda pid, ticks: False)

    assert run_github_company_trial._job_status(job).status == "failed"
    assert run_github_company_trial._load_job_state(job).failure_kind == "worker_lost"


def test_background_status_reports_only_bounded_content_free_embedding_progress(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = tmp_path / "job"
    job.mkdir(mode=0o700)
    run_github_company_trial._write_job_contract(
        job / "state.json",
        run_github_company_trial._new_job_state(
            job_id="f" * 32,
            attempt=1,
            status="running",
            worker_pid=555,
            worker_start_ticks=111,
            child_pid=556,
            child_start_ticks=222,
        ),
        replace=False,
    )
    progress = run_github_company_trial.GitHubComposeEmbeddingProgressV1(
        provider_repository_id=501,
        generation_id="gix_v1_" + "a" * 64,
        total_chunks=5_555,
        reused_chunks=800,
        completed_chunks=1_600,
        updated_at="2026-09-24T12:00:00Z",
    )
    run_github_company_trial._write_job_contract(job / "progress-1.json", progress, replace=False)
    monkeypatch.setattr(run_github_company_trial, "_process_matches", lambda pid, ticks: True)

    state = run_github_company_trial._job_status(job)

    assert state.status == "running"
    assert state.embedding_progress == progress
    assert "source" not in state.model_dump_json()
    assert "text" not in state.model_dump_json()

    with pytest.raises(ValueError, match="progress counts"):
        run_github_company_trial.GitHubComposeEmbeddingProgressV1(
            provider_repository_id=501,
            generation_id="gix_v1_" + "a" * 64,
            total_chunks=10,
            reused_chunks=8,
            completed_chunks=7,
            updated_at="2026-09-24T12:00:00Z",
        )


def test_background_worker_enforces_deadline_and_kills_matching_child_group(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = tmp_path / "job"
    job.mkdir(mode=0o700)
    request = run_github_company_trial.GitHubComposeJobRequestV1(
        qualification_roots=(str(tmp_path / "q"),),
        repository_roots=(str(tmp_path / "r"),),
        database_url_environment="FYRALIS_TEST_DATABASE_URL",
        output_directory=str(tmp_path / "out"),
        max_observations=20,
        max_evidence=30,
        assimilation_batch_size=10,
        code_embedding_model_root=None,
        timeout_seconds=60,
        nice_increment=10,
    )
    run_github_company_trial._write_job_contract(job / "request.json", request, replace=False)
    run_github_company_trial._write_job_contract(
        job / "state.json",
        run_github_company_trial._new_job_state(
            job_id="e" * 32,
            attempt=1,
            status="queued",
            worker_pid=os.getpid(),
            worker_start_ticks=456,
        ),
        replace=False,
    )

    class Process:
        pid = 8765

        def wait(self, timeout: int) -> int:
            raise subprocess.TimeoutExpired(cmd="compose", timeout=timeout)

    monkeypatch.setenv("FYRALIS_TEST_DATABASE_URL", "postgresql://secret")
    monkeypatch.setattr(
        run_github_company_trial.subprocess,
        "Popen",
        lambda *args, **kwargs: Process(),
    )
    monkeypatch.setattr(run_github_company_trial, "_process_start_ticks", lambda pid: 456)
    monkeypatch.setattr(run_github_company_trial, "_process_matches", lambda pid, ticks: True)
    monkeypatch.setattr(run_github_company_trial.os, "nice", lambda value: value)
    signaled: list[tuple[int, int]] = []
    monkeypatch.setattr(
        run_github_company_trial.os,
        "killpg",
        lambda pid, signal_number: signaled.append((pid, signal_number)),
    )
    killed: list[tuple[int, int]] = []
    monkeypatch.setattr(
        run_github_company_trial.os,
        "kill",
        lambda pid, signal_number: killed.append((pid, signal_number)),
    )

    assert run_github_company_trial._run_compose_job_worker(job) == 78
    state = run_github_company_trial._load_job_state(job)
    assert state.status == "timed_out"
    assert state.failure_kind == "deadline_exceeded"
    assert signaled == [(os.getpgrp(), run_github_company_trial.signal.SIGTERM)]
    assert killed == [(8765, run_github_company_trial.signal.SIGKILL)]


def test_background_cancel_signals_only_matching_process_identities(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = tmp_path / "job"
    job.mkdir(mode=0o700)
    run_github_company_trial._write_job_contract(
        job / "state.json",
        run_github_company_trial._new_job_state(
            job_id="c" * 32,
            attempt=1,
            status="running",
            worker_pid=700,
            worker_start_ticks=701,
            child_pid=800,
            child_start_ticks=801,
        ),
        replace=False,
    )
    (job / "progress-1.json").write_bytes(b"{")
    (job / "progress-1.json").chmod(0o600)
    monkeypatch.setattr(run_github_company_trial, "_process_matches", lambda pid, ticks: True)
    signaled: list[tuple[int, int]] = []
    monkeypatch.setattr(
        run_github_company_trial.os,
        "killpg",
        lambda pid, signal_number: signaled.append((pid, signal_number)),
    )

    state = run_github_company_trial._cancel_job(job)

    assert state.status == "cancelled"
    assert state.failure_kind == "operator_cancelled"
    assert signaled == [(700, run_github_company_trial.signal.SIGTERM)]


def test_background_retry_requires_terminal_state_and_increments_attempt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = tmp_path / "job"
    job.mkdir(mode=0o700)
    request = run_github_company_trial.GitHubComposeJobRequestV1(
        qualification_roots=(str(tmp_path / "q"),),
        repository_roots=(str(tmp_path / "r"),),
        database_url_environment="FYRALIS_TEST_DATABASE_URL",
        output_directory=str(tmp_path / "out"),
        max_observations=20,
        max_evidence=30,
        assimilation_batch_size=10,
        code_embedding_model_root=None,
        timeout_seconds=7200,
        nice_increment=10,
    )
    run_github_company_trial._write_job_contract(job / "request.json", request, replace=False)
    run_github_company_trial._write_job_contract(
        job / "progress-1.json",
        run_github_company_trial.GitHubComposeEmbeddingProgressV1(
            provider_repository_id=501,
            generation_id="gix_v1_" + "a" * 64,
            total_chunks=12,
            reused_chunks=0,
            completed_chunks=8,
            updated_at="2026-09-24T12:00:00Z",
        ),
        replace=False,
    )
    run_github_company_trial._write_job_contract(
        job / "state.json",
        run_github_company_trial._new_job_state(
            job_id="d" * 32,
            attempt=1,
            status="timed_out",
            worker_pid=None,
            worker_start_ticks=None,
            failure_kind="deadline_exceeded",
        ),
        replace=False,
    )
    monkeypatch.setenv("FYRALIS_TEST_DATABASE_URL", "postgresql://secret")
    monkeypatch.setattr(
        run_github_company_trial,
        "_spawn_job_worker",
        lambda job_directory: SimpleNamespace(pid=999),
    )
    monkeypatch.setattr(run_github_company_trial, "_process_start_ticks", lambda pid: 1000)

    state = run_github_company_trial._retry_job(job)

    assert state.status == "queued"
    assert state.attempt == 2
    assert state.worker_pid == 999
    assert state.job_id == "d" * 32
    assert run_github_company_trial._job_status(job).embedding_progress is None


def test_embedding_identity_is_explicit_and_pinned() -> None:
    identity = run_github_company_trial.CodeIndexGenerationIdentityV1(
        tenant_id="tenant-synthetic",
        source_instance_id="github:synthetic",
        installation_generation=3,
        provider_repository_id=501,
        repository_commit_sha="a" * 40,
        branch_role="default",
        file_selection_policy_digest=COCOINDEX_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
        tree_sitter_grammar_bundle_digest=COCOINDEX_GRAMMAR_BUNDLE_DIGEST_V1,
        tree_sitter_grammars=COCOINDEX_GRAMMAR_PROFILE_V1,
        chunking_policy_digest=COCOINDEX_CHUNKING_POLICY_DIGEST_V1,
        scip_indexer_matrix_digest=None,
        dependency_resolver_policy_digest="7" * 64,
        embedding_model_digest=None,
        embedding_dimensions=None,
        graph_schema_version=1,
    )

    unchanged = run_github_company_trial._embedding_identity(identity, enabled=False)
    embedded = run_github_company_trial._embedding_identity(identity, enabled=True)

    assert unchanged == identity
    assert embedded.embedding_model_digest == JINA_CODE_MODEL_DIGEST_V1
    assert embedded.embedding_dimensions == JINA_CODE_MODEL_DIMENSIONS_V1
    assert embedded != identity


def test_pr_overlay_cli_requires_sealed_inputs_and_separate_exact_checkouts() -> None:
    args = run_github_company_trial.build_parser().parse_args(
        [
            "compose-pr-overlay",
            "--qualification-root",
            "/tmp/qualification",
            "--acquisition-authority",
            "/tmp/acquisition.json",
            "--acquisition-authority-sha256",
            "a" * 64,
            "--pull-custody-root",
            "/tmp/pull-custody",
            "--pull-custody-receipt",
            "/tmp/pull-receipt.json",
            "--pull-custody-receipt-sha256",
            "b" * 64,
            "--base-repository-root",
            "/tmp/base",
            "--head-repository-root",
            "/tmp/head",
            "--composition-receipt",
            "/tmp/composition.json",
            "--composition-receipt-sha256",
            "c" * 64,
            "--database-url-env",
            "FYRALIS_TEST_DATABASE_URL",
            "--output",
            "/tmp/overlay.json",
            "--overlay-output",
            "/tmp/overlay-contract.json",
            "--code-embedding-model-root",
            "/tmp/pinned-code-model",
        ]
    )

    assert args.command == "compose-pr-overlay"
    assert args.base_repository_root == Path("/tmp/base")
    assert args.head_repository_root == Path("/tmp/head")
    assert args.overlay_output == Path("/tmp/overlay-contract.json")
    assert args.code_embedding_model_root == Path("/tmp/pinned-code-model")
    assert not hasattr(args, "acknowledge_external_model_data_egress")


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


def test_overlay_checkout_verifier_is_read_only_exact_and_clean(tmp_path: Path) -> None:
    repository = tmp_path / "repository"
    commit = _repository(repository)
    verifier = LocalGitExactCheckoutVerifierV1()

    assert verifier.verify(repository.resolve(), commit) == commit
    with pytest.raises(ValueError, match="expected commit"):
        verifier.verify(repository.resolve(), "b" * 40)
    (repository / "untracked.rs").write_text("pub fn untracked() {}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="clean checkout"):
        verifier.verify(repository.resolve(), commit)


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
            "--code-embedding-model-root",
            "/tmp/pinned-code-model",
            "--output",
            "/tmp/live.json",
            "--acknowledge-physical-call-ceiling",
            "12",
        ]
    )
    assert required.require_code_context is True
    assert required.evidence_only_control is False
    assert required.code_embedding_model_root == Path("/tmp/pinned-code-model")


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
    model_root = tmp_path / "pinned-model"
    model_root.mkdir()
    job = tmp_path / "job"
    job.mkdir(mode=0o700)
    progress_path = job / "progress-1.json"
    monkeypatch.setattr(
        run_github_company_trial,
        "PinnedJinaCodeEmbedderV1",
        lambda _root: _FakePinnedCodeEmbedder(),
    )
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
                "--code-embedding-model-root",
                str(model_root),
                "--job-progress-file",
                str(progress_path),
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
    reconciliation = json.loads((output / "overlay-reconciliation-receipt.json").read_text())
    assert reconciliation == {
        "completed_at": reconciliation["completed_at"],
        "connector_installation_id": "installation-synthetic",
        "installation_generation": 7,
        "open_pulls": [],
        "retired_overlay_count": 0,
        "schema_version": "github-overlay-reconciliation-v1",
        "source_instance_id": "github:synthetic",
        "tenant_id": "tenant-synthetic",
    }
    assert (output / "overlay-reconciliation-receipt.json").stat().st_mode & 0o077 == 0
    progress = run_github_company_trial.GitHubComposeEmbeddingProgressV1.model_validate_json(
        progress_path.read_bytes(), strict=True
    )
    assert progress.provider_repository_id == 501
    assert progress.completed_chunks == progress.total_chunks
    assert progress_path.stat().st_mode & 0o077 == 0
    evidence_repositories = run_github_company_trial._github_evidence_repository_ids(
        run_github_company_trial._connect(postgres_database_url),
        run_github_company_trial._combined_qualification([qualification]),
    )
    assert len(evidence_repositories) == composition["work_evidence_count"]
    assert set(evidence_repositories.values()) == {501}
    bundle = run_github_company_trial._combined_qualification([qualification])
    composition_contract = run_github_company_trial.GitHubRepositoryCompositionReceiptV1(
        **composition
    )
    factory = run_github_company_trial._v2_code_search_factory(
        run_github_company_trial._connect(postgres_database_url),
        bundle=bundle,
        composition=composition_contract,
        principal=PrincipalContext(
            tenant_id=bundle.authority.installation.tenant_id,
            principal_id=PrincipalId("provider-free-v2-proof"),
            compartments=frozenset(
                item
                for access in bundle.authority.accepted_repository_access
                for item in access.access.required_compartments
            ),
            policy_version=1,
        ),
        embedding_model=_FakePinnedCodeEmbedder(),
    )
    evidence_id = next(iter(evidence_repositories))
    snapshot = RetrievalSnapshot.model_construct(
        scope_id="scope-provider-free-v2",
        access_scope_digest="a" * 64,
    )
    handle = make_run_handle(
        bundle.authority.installation.tenant_id,
        snapshot,
        HandleKind.EVIDENCE,
        str(evidence_id),
    )
    turn = SemanticTurnRequest.model_construct(
        context=ContextBundle.model_construct(
            tenant_id=bundle.authority.installation.tenant_id,
            snapshot=snapshot,
        ),
        model_evidence_handles=(handle,),
        object_local_states=(),
    )
    code_result = factory(turn)(
        InlineCodeSearchToolRequestV2(
            needs=(
                InlineCodeSearchToolNeedV2(
                    question="Where is startup behavior implemented?",
                    evidence_handles=(handle.token,),
                ),
            )
        )
    )
    assert code_result.repository_ids_searched == (501,)
    assert code_result.excerpts
    assert all(item.repository_commit_sha == commit for item in code_result.excerpts)
    assert any("semantic" in item.retrieval_routes for item in code_result.excerpts)
    preflight_value = json.loads(preflight.read_text())
    think = json.loads(scripted.read_text())
    assert composition["code_tree_sitter_complete"] is True
    assert composition["code_extraction_profile"] == "cocoindex_core_v1"
    assert composition["code_syntax_diagnostics_available"] is False
    assert composition["code_symbol_enrichment_eligible_files"] == 1
    assert composition["code_symbol_enrichment_completed_files"] == 1
    assert composition["code_symbol_enrichment_failed_files"] == 0
    assert composition["code_embedding_enabled"] is True
    assert composition["code_embedding_complete"] is True
    assert (
        composition["code_embedded_chunks"] + composition["code_reused_chunk_embeddings"]
        == composition["code_chunk_count"]
    )
    assert composition["work_ready_routes"] == composition["work_evidence_count"]
    assert (
        preflight_value["controls"]["semantic_config"]["prompt_version"]
        == "semantic-object-state-only-v53"
    )
    assert (
        preflight_value["controls"]["semantic_config"]["protocol_version"] == "capability-calls-v35"
    )
    assert think["completed_batches"] == 1
    assert think["physical_calls"] == 1


def test_two_repository_compose_preflight_and_scripted_think_share_one_authority(
    tmp_path: Path,
    postgres_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository_501 = tmp_path / "repository-501"
    repository_902 = tmp_path / "repository-902"
    commit_501 = _repository(repository_501)
    commit_902 = _repository(repository_902)
    qualification_501 = tmp_path / "qualification-501"
    qualification_902 = tmp_path / "qualification-902"
    qualification_501.mkdir()
    qualification_902.mkdir()
    _write_bundle(qualification_501, commit=commit_501, repository_id=501)
    _write_bundle(qualification_902, commit=commit_902, repository_id=902)
    output = tmp_path / "multi-output"
    monkeypatch.setenv("FYRALIS_GITHUB_TEST_DATABASE_URL", postgres_database_url)

    common_qualifications = [
        "--qualification-root",
        str(qualification_902),
        "--qualification-root",
        str(qualification_501),
    ]
    assert (
        run_github_company_trial.main(
            [
                "compose",
                *common_qualifications,
                "--repository-root",
                str(repository_902),
                "--repository-root",
                str(repository_501),
                "--database-url-env",
                "FYRALIS_GITHUB_TEST_DATABASE_URL",
                "--output-directory",
                str(output),
                "--assimilation-batch-size",
                "8",
            ]
        )
        == 0
    )
    work = output / "work-import-receipt.json"
    composition = json.loads((output / "repository-composition-receipt.json").read_text())
    reconciliation = json.loads((output / "overlay-reconciliation-receipt.json").read_text())
    assert composition["schema_version"] == "github-multi-repository-composition-v1"
    assert composition["repository_ids"] == [501, 902]
    assert [item["provider_repository_id"] for item in composition["repositories"]] == [501, 902]
    assert reconciliation["open_pulls"] == []
    assert reconciliation["retired_overlay_count"] == 0
    combined = run_github_company_trial._combined_qualification(
        [qualification_902, qualification_501]
    )
    parsed_composition = (
        run_github_company_trial.GitHubMultiRepositoryCompositionReceiptV1.model_validate_json(
            (output / "repository-composition-receipt.json").read_bytes(), strict=True
        )
    )
    assert callable(
        run_github_company_trial._v2_code_search_factory(
            run_github_company_trial._connect(postgres_database_url),
            bundle=combined,
            composition=parsed_composition,
            principal=PrincipalContext(
                tenant_id=combined.authority.installation.tenant_id,
                principal_id=PrincipalId("provider-free-multi-v2-proof"),
                compartments=frozenset(
                    item
                    for access in combined.authority.accepted_repository_access
                    for item in access.access.required_compartments
                ),
                policy_version=1,
            ),
        )
    )
    with pytest.raises(ValueError, match="complete vectors for every Repository"):
        run_github_company_trial._v2_code_search_factory(
            run_github_company_trial._connect(postgres_database_url),
            bundle=combined,
            composition=parsed_composition,
            principal=PrincipalContext(
                tenant_id=combined.authority.installation.tenant_id,
                principal_id=PrincipalId("provider-free-incomplete-vector-proof"),
                compartments=frozenset(
                    item
                    for access in combined.authority.accepted_repository_access
                    for item in access.access.required_compartments
                ),
                policy_version=1,
            ),
            embedding_model=_FakePinnedCodeEmbedder(),
        )
    preflight = output / "think-preflight-receipt.json"
    assert (
        run_github_company_trial.main(
            [
                "think-preflight",
                *common_qualifications,
                "--database-url-env",
                "FYRALIS_GITHUB_TEST_DATABASE_URL",
                "--import-receipt",
                str(work),
                "--import-receipt-sha256",
                hashlib.sha256(work.read_bytes()).hexdigest(),
                "--output",
                str(preflight),
                "--batch-size",
                "8",
            ]
        )
        == 0
    )
    preflight_value = json.loads(preflight.read_text())
    assert preflight_value["repository_ids"] == [501, 902]

    scripted = output / "think-scripted-receipt.json"
    assert (
        run_github_company_trial.main(
            [
                "think-scripted",
                *common_qualifications,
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
    assert json.loads(scripted.read_text())["completed_batches"] == 1
