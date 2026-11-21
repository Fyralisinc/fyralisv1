"""No paid contact: the new runner's actual gate and shared transport wiring."""

import json
from unittest.mock import Mock

import pytest

from scripts.qualify_slack_jira_work import REQUIRED, Gate, require_gate
from scripts.unfamiliar_work_transport import ModelAllowance


@pytest.mark.parametrize("fault", ["missing", "foreign", "stale", "failed", "incomplete"])
def test_gate_refuses_before_allowance_or_provider(tmp_path, fault):
    path = tmp_path / "gate.json"
    gate = Gate(
        run_id="current",
        source_manifest={"source": "sha"},
        checks={key: True for key in REQUIRED},
        native_probe={},
    )
    raw = gate.model_dump(mode="json")
    if fault == "foreign":
        raw["run_id"] = "other"
    elif fault == "stale":
        raw["source_manifest"] = {"source": "old"}
    elif fault == "failed":
        raw["checks"]["native_cases"] = False
    elif fault == "incomplete":
        raw["checks"].pop("native_cases")
    if fault != "missing":
        path.write_text(json.dumps(raw))
    with pytest.raises((OSError, ValueError)):
        ModelAllowance(
            tmp_path,
            path,
            "current",
            "gpt-6.1-sol",
            gate_reader=require_gate,
            manifest_reader=lambda: {"source": "sha"},
        )
    assert not (tmp_path / "model-contacts.jsonl").exists()
    assert not (tmp_path / "allowance-opened.json").exists()
    assert not (tmp_path / "private-model-home").exists()


def test_transport_validate_keeps_injected_source_gate(tmp_path):
    control = object.__new__(ModelAllowance)
    control.gate, control.run_id = tmp_path / "gate.json", "current"
    control.manifest_reader = lambda: {"fresh": "sha"}
    control.gate_reader = Mock(
        return_value=Gate(
            run_id="current",
            source_manifest={"fresh": "sha"},
            checks={key: True for key in REQUIRED},
            native_probe={},
        )
    )
    import time

    control.started = time.monotonic()
    control.unknown = False
    control.validate()
    control.gate_reader.assert_called_once_with(control.gate, "current", {"fresh": "sha"})
