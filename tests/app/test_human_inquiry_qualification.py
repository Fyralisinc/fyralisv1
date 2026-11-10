"Dispatch admission must fail before native processing when proof is unusable."

import json
from pathlib import Path

import pytest

from fyralis.app.human_inquiry_qualification import CHECKS, HumanInquiryDispatchGate, source_files


def test_dispatch_requires_current_complete_passing_receipt(tmp_path):
    root = Path(__file__).resolve().parents[2]
    path = tmp_path / "native-proof.json"
    gate = HumanInquiryDispatchGate(path, root)
    with pytest.raises(PermissionError):
        gate()
    data = {
        "schema_version": "human-inquiry-native-proof-v1",
        "checks": dict.fromkeys(CHECKS, True),
        "source_files": source_files(root),
    }
    path.write_text(json.dumps(data))
    gate()
    for change in (
        {"checks": {**data["checks"], "native_loop": False}},
        {"checks": {k: v for k, v in data["checks"].items() if k != "contracts"}},
        {"source_files": {**data["source_files"], "foreign.py": "foreign-source"}},
        {"source_files": {}},
        {"schema_version": "unrecognized"},
    ):
        path.write_text(json.dumps({**data, **change}))
        with pytest.raises(PermissionError):
            gate()
    path.write_text("{not json")
    with pytest.raises(PermissionError):
        gate()
