import json
import os
import subprocess
import sys
from pathlib import Path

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
