import json
import pathlib
import subprocess
import sys

root = pathlib.Path.cwd()
audit = pathlib.Path(__file__).parent
original_popen = subprocess.Popen

class GuardedPopen(original_popen):
    def __init__(self, command, *args, **kwargs):
        if isinstance(command, (list, tuple)) and command:
            name = pathlib.Path(str(command[0])).name
            if name in {"codex", "codex-cli"} and "exec" in command:
                raise AssertionError("Live Codex execution is forbidden in consolidation checks")
        super().__init__(command, *args, **kwargs)

subprocess.Popen = GuardedPopen
import pytest
targets = json.loads((audit / "focused-native-targets.json").read_text())
raise SystemExit(pytest.main(["-x", "--tb=short", "--junitxml=" + str(audit / "pytest-native.xml"), *sys.argv[1:], *targets]))
