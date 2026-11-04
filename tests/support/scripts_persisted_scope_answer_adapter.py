"""Shared scenario builders; contains no test cases."""

import json
from pathlib import Path

from fyralis.semantic_loop import SemanticTurnRequest


def packet():
    row = json.loads(Path("benchmarks/persisted_scope_v1/original-18.json").read_text())
    return SemanticTurnRequest.model_validate_json(json.dumps(row["request"]), strict=False)
