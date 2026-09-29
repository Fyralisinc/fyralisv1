import subprocess

import pytest


def test_unmocked_model_process_is_rejected_before_launch():
    with pytest.raises(AssertionError, match="provider-free"):
        subprocess.Popen(("codex", "exec", "a test must never send this"))
