"""Observe real preview startup without enabling model calls or Learning."""

import json
import os
import subprocess
from pathlib import Path

from scripts import serve_company_preview as preview
from tests.conftest import _provider_free_popen
from tests.support.workflow_teaching_browser import NoOutbound


def main():
    destination = Path(os.environ["FYRALIS_SETTINGS_PROOF_SNAPSHOT"])
    guard = NoOutbound()
    guard.install()
    subprocess.Popen = _provider_free_popen(subprocess.Popen)
    original = preview.compose_runtime
    runtime = None
    model = None

    def compose(*args, **kwargs):
        nonlocal runtime, model
        runtime = original(*args, **kwargs)
        model = args[1]
        assert runtime.learning_worker is None and runtime.scientific_learning_loop is None
        assert runtime.work is None and runtime.work_installation is None
        snapshot()
        return runtime

    def snapshot():
        if runtime is None:
            return
        value = {
            "pid": os.getpid(),
            "active": runtime.runtime_settings.active.model_dump(mode="json"),
            "ask": runtime.answering.product_config.model_dump(mode="json"),
            "goals": runtime.goal_gaps._config.model_dump(mode="json"),
            "assimilation": runtime.config.model_dump(mode="json"),
            "batch_size": runtime.assimilation.batch_target_size,
            "max_attempts": runtime.assimilation._max_attempts,
            "provider": {
                key: getattr(model.config, key)
                for key in ("native_context_characters", "native_tool_calls", "response_bytes")
            },
            "learning_absent": True,
            "work_absent": True,
            "external_attempts": guard.attempts,
            "network_negative_control": guard.negative_control,
        }
        destination.write_text(json.dumps(value, indent=2) + "\n")

    preview.compose_runtime = compose
    try:
        preview.main()
    finally:
        snapshot()
        destination.with_suffix(".guard.json").write_text(
            json.dumps({"external_attempts": guard.attempts}) + "\n"
        )


if __name__ == "__main__":
    main()
