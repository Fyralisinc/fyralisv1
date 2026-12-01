import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from fyralis.code_index.gopls_process import WorkspaceTreeLimitsV1
from fyralis.code_index.scip_runner import (
    ScipRunnerArtifactKindV1,
    ScipRunnerArtifactSpecV1,
    ScipRunnerBundleV1,
    derive_scip_runner_bundle_digest_v1,
    scip_runner_tree_sha256_v1,
)

ROOT = Path(__file__).parents[2]


def test_disabled_candidate_command_needs_no_execution_paths(tmp_path: Path) -> None:
    policy = tmp_path / "policy.json"
    invocation = tmp_path / "invocation.json"
    output = tmp_path / "output"
    policy.write_text(
        json.dumps(
            {
                "schema_version": "scip-enrichment-policy-v1",
                "mode": "disabled",
                "indexer_matrix": None,
            }
        )
    )
    invocation.write_text(
        json.dumps(
            {
                "schema_version": "scip-runner-invocation-v1",
                "language": "go",
                "indexer_arguments": ["index", "--output", "/state/index.scip"],
            }
        )
    )

    result = subprocess.run(
        (
            sys.executable,
            str(ROOT / "scripts" / "run_scip_candidate.py"),
            "--policy-file",
            str(policy.resolve()),
            "--invocation-file",
            str(invocation.resolve()),
            "--output-directory",
            str(output.resolve()),
        ),
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert json.loads((output / "receipt.json").read_bytes())["status"] == "disabled"
    assert sorted(path.name for path in output.iterdir()) == ["receipt.json"]
    assert (output / "receipt.json").stat().st_mode & 0o077 == 0


@pytest.mark.skipif(not Path("/usr/bin/bwrap").exists(), reason="Bubblewrap is unavailable")
def test_candidate_command_executes_a_digest_bound_runner_bundle(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    toolchain = tmp_path / "toolchain"
    state = tmp_path / "state"
    output = tmp_path / "output"
    workspace.mkdir()
    toolchain.mkdir()
    state.mkdir(mode=0o700)
    (workspace / "main.go").write_text("package main\n")
    (toolchain / "VERSION").write_text("synthetic\n")
    indexer = tmp_path / "indexer"
    cli = tmp_path / "scip"
    indexer.write_text("#!/bin/sh\nprintf index > /state/index.scip\n")
    cli.write_text(
        "#!/bin/sh\n"
        'if [ "$1" = lint ]; then exit 0; fi\n'
        'printf \'{"metadata":{},"documents":[]}\'\n'
    )
    indexer.chmod(0o700)
    cli.chmod(0o700)

    def digest(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    bundle = ScipRunnerBundleV1(
        entries=(
            ScipRunnerArtifactSpecV1(
                name="indexer",
                kind=ScipRunnerArtifactKindV1.FILE,
                guest_path="/runner/indexer",
                artifact_sha256=digest(indexer),
            ),
            ScipRunnerArtifactSpecV1(
                name="toolchain",
                kind=ScipRunnerArtifactKindV1.TREE,
                guest_path="/runner/toolchain",
                artifact_sha256=scip_runner_tree_sha256_v1(
                    toolchain,
                    limits=WorkspaceTreeLimitsV1(
                        max_files=10,
                        max_file_bytes=1_000,
                        max_total_bytes=2_000,
                    ),
                ),
            ),
        )
    )
    matrix = tmp_path / "matrix.json"
    bundle_path = tmp_path / "bundle.json"
    invocation = tmp_path / "invocation.json"
    matrix.write_text(
        json.dumps(
            {
                "schema_version": "scip-indexer-matrix-v1",
                "entries": [
                    {
                        "schema_version": "scip-indexer-spec-v1",
                        "language": "go",
                        "tool_name": "synthetic",
                        "tool_version": "1",
                        "runner_artifact_sha256": derive_scip_runner_bundle_digest_v1(bundle),
                        "scip_cli_version": "1",
                        "scip_cli_artifact_sha256": digest(cli),
                        "position_encoding": "utf8_code_unit",
                        "requires_build_environment": True,
                    }
                ],
            }
        )
    )
    bundle_path.write_text(bundle.model_dump_json())
    invocation.write_text(
        json.dumps(
            {
                "schema_version": "scip-runner-invocation-v1",
                "language": "go",
                "indexer_guest_path": "/runner/indexer",
                "indexer_arguments": ["index", "--output", "/state/index.scip"],
                "environment": [],
            }
        )
    )

    result = subprocess.run(
        (
            sys.executable,
            str(ROOT / "scripts" / "run_scip_candidate.py"),
            "--candidate-matrix-file",
            str(matrix.resolve()),
            "--runner-bundle-file",
            str(bundle_path.resolve()),
            "--runner-binding",
            f"indexer={indexer.resolve()}",
            "--runner-binding",
            f"toolchain={toolchain.resolve()}",
            "--invocation-file",
            str(invocation.resolve()),
            "--workspace",
            str(workspace.resolve()),
            "--state-parent",
            str(state.resolve()),
            "--indexer",
            str(indexer.resolve()),
            "--scip-cli",
            str(cli.resolve()),
            "--output-directory",
            str(output.resolve()),
        ),
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert json.loads((output / "receipt.json").read_bytes())["status"] == "candidate_complete"
    assert sorted(path.name for path in output.iterdir()) == [
        "index.json",
        "index.scip",
        "receipt.json",
    ]
