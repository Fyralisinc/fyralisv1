import os
import subprocess
import sys
from pathlib import Path

import pytest

from fyralis.providers.codex_transport import _run_process


@pytest.fixture
def launch_spy(forbid_live_model_processes):
    calls = []

    def launch(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("unexpected terminal process launch")

    forbid_live_model_processes(launch)
    return calls


@pytest.mark.parametrize(
    "command",
    [
        ("codex", "exec", "must not send"),
        ["/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex", "exec"],
        (b"codex", b"exec"),
        (Path("/unavailable/bin/codex"), "exec"),
        ("CODEX.EXE", "exec"),
        (r"C:\\unavailable\\codex.exe", "exec"),
    ],
)
def test_unmocked_model_process_is_rejected_before_launch(command, launch_spy):
    with pytest.raises(AssertionError, match="provider-free tests cannot launch"):
        subprocess.Popen(command)
    assert launch_spy == []


@pytest.mark.parametrize("helper", [subprocess.run, subprocess.call, subprocess.check_output])
def test_subprocess_helpers_share_the_live_model_guard(helper, launch_spy):
    with pytest.raises(AssertionError, match="provider-free tests cannot launch"):
        helper(("codex", "exec", "must not send"))
    assert launch_spy == []


def test_executable_override_cannot_bypass_the_guard(launch_spy):
    with pytest.raises(AssertionError, match="provider-free tests cannot launch"):
        subprocess.Popen(("innocent-argv0",), executable="/unavailable/bin/codex")
    with pytest.raises(AssertionError, match="provider-free tests cannot launch"):
        subprocess.Popen(("innocent-argv0",), -1, "/unavailable/bin/codex")
    assert launch_spy == []


def test_keyword_args_cannot_bypass_the_guard(launch_spy):
    with pytest.raises(AssertionError, match="provider-free tests cannot launch"):
        subprocess.Popen(args=("codex", "exec"))
    assert launch_spy == []


def test_resolved_aliases_cannot_bypass_the_guard(tmp_path, launch_spy):
    target = tmp_path / "codex"
    target.write_text("must never execute\n")
    target.chmod(0o700)
    alias = tmp_path / "provider-alias"
    alias.symlink_to(target)
    for executable in (alias, alias.name):
        with pytest.raises(AssertionError, match="provider-free tests cannot launch"):
            subprocess.Popen((executable, "exec"), env={"PATH": str(tmp_path)})
    with pytest.raises(AssertionError, match="provider-free tests cannot launch"):
        subprocess.Popen((alias.name, "exec"), env={"PATH": "."}, cwd=tmp_path)
    assert launch_spy == []


@pytest.mark.parametrize(
    ("command", "kwargs"),
    [
        ("codex exec 'must not send'", {"shell": True}),
        ("echo simulated;codex exec 'must not send'", {"shell": True}),
        (("/bin/sh", "-c", "codex exec 'must not send'"), {}),
        (("/usr/bin/env", "codex", "exec"), {}),
    ],
)
def test_explicit_shell_and_env_wrappers_cannot_bypass_the_guard(command, kwargs, launch_spy):
    with pytest.raises(AssertionError, match="provider-free tests cannot launch"):
        subprocess.Popen(command, **kwargs)
    assert launch_spy == []


def test_actual_provider_transport_is_rejected_before_launch(tmp_path, launch_spy):
    executable = tmp_path / "never-created" / "codex"
    assert not executable.exists()
    with pytest.raises(AssertionError, match="provider-free tests cannot launch"):
        _run_process((str(executable), "exec"), "must not send", tmp_path, 1)
    assert launch_spy == []


def test_explicit_simulated_transport_remains_available(tmp_path):
    script = tmp_path / "simulated-provider.py"
    script.write_text("import sys\nprint('simulated ' + sys.argv[1])\n")
    completed = subprocess.run(
        (sys.executable, str(script), "codex"), capture_output=True, text=True, check=True
    )
    assert completed.stdout == "simulated codex\n"


def test_safe_process_arguments_are_forwarded_unchanged(forbid_live_model_processes):
    result = object()
    calls = []

    def launch(*args, **kwargs):
        calls.append((args, kwargs))
        return result

    forbid_live_model_processes(launch)
    command = (sys.executable, "-c", "print('simulated')")
    environment = {**os.environ, "SIMULATED_PROVIDER": "1"}
    assert subprocess.Popen(command, env=environment, text=True) is result
    assert calls == [((command,), {"env": environment, "text": True})]
