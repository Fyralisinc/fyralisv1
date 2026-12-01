"""Execute the real aggregate recipe with bounded stand-ins for its leaf groups."""

import shlex
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
GROUPS = (
    "test-assimilation-fast",
    "typecheck",
    "architecture",
    "contracts",
    "test-assimilation-integration",
    "test-operation-lifecycle",
)


@pytest.mark.parametrize("failed_group", [None, "consolidation-check", *GROUPS])
def test_assimilation_aggregate_reports_each_group_and_retains_failure(tmp_path, failed_group):
    log = tmp_path / "groups.txt"
    runner = tmp_path / "leaf.py"
    runner.write_text(
        "import pathlib, sys\n"
        "with pathlib.Path(sys.argv[1]).open('a') as stream:\n"
        "    stream.write(sys.argv[2] + '\\n')\n"
        "raise SystemExit(1 if sys.argv[2] == sys.argv[3] else 0)\n"
    )
    # Child make discovers this same file. Including the actual repository recipe
    # tests its control flow while leaf overrides avoid unrelated tests/model calls.
    makefile = f"include {ROOT / 'Makefile'}\n"
    for target in ("consolidation-check", *GROUPS):
        command = shlex.join((sys.executable, str(runner), str(log), target, failed_group or ""))
        makefile += f"{target}:\n\t{command}\n"
    (tmp_path / "Makefile").write_text(makefile)
    result = subprocess.run(
        ("make", "test-assimilation-gate"),
        cwd=tmp_path,
        text=True,
        capture_output=True,
        timeout=30,
    )
    observed = log.read_text().splitlines()
    assert observed[0] == "consolidation-check"
    if failed_group == "consolidation-check":
        assert observed == ["consolidation-check"]
    else:
        assert [name for name in observed if name != "consolidation-check"] == list(GROUPS)
    assert (result.returncode == 0) == (failed_group is None), result.stdout + result.stderr
