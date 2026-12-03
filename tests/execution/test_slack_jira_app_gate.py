"""App source gates fail before any allowance/provider can be opened."""

import json

import pytest

from scripts.qualify_slack_jira_app import REQUIRED, AppGate, require_gate
from scripts.unfamiliar_work_transport import ModelAllowance


@pytest.mark.parametrize("fault", ["missing", "stale", "foreign", "failed", "incomplete"])
def test_app_gate_blocks_before_contact(tmp_path, fault):
    gate = AppGate(
        run_id="app-run",
        source_manifest={"source": "current"},
        checks={key: True for key in REQUIRED},
        native_probe={},
    )
    raw = gate.model_dump(mode="json")
    if fault == "stale":
        raw["source_manifest"] = {"source": "old"}
    elif fault == "foreign":
        raw["run_id"] = "another-run"
    elif fault == "failed":
        raw["checks"]["app_ui"] = False
    elif fault == "incomplete":
        raw["checks"].pop("app_ui")
    path = tmp_path / "gate.json"
    if fault != "missing":
        path.write_text(json.dumps(raw))
    with pytest.raises((OSError, ValueError)):
        ModelAllowance(
            tmp_path,
            path,
            "app-run",
            "gpt-6.1-sol",
            gate_reader=require_gate,
            manifest_reader=lambda: {"source": "current"},
        )
    assert not (tmp_path / "model-contacts.jsonl").exists()
    assert not (tmp_path / "allowance-opened.json").exists()
