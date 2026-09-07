import json
from pathlib import Path

import pytest

from fyralis.providers.codex_cli import _strict_output_schema
from fyralis.semantic_loop import SemanticTurnRequest
from scripts.persisted_scope_answer_adapter import answer_schema, compile_answers


def packet():
    row = json.loads(Path("benchmarks/persisted_scope_v1/original-18.json").read_text())
    return SemanticTurnRequest.model_validate_json(json.dumps(row["request"]), strict=False)


def proposal(req):
    target = next(s for s in req.object_local_states if s.entries)
    entry = target.entries[0]
    return {
        "calls": [
            {
                "tool": "update_object_state",
                "object": target.object_handle.token,
                "add": [],
                "support": [],
                "close": [],
                "resolve": [
                    {
                        "entry": entry.entry.token,
                        "statement": entry.statement,
                        "reason": "The original complete answer remains warranted.",
                        "basis_evidence_handles": [],
                        "epistemic_form": "attributed_report",
                        "support_mode": "extend",
                    }
                ],
            }
        ]
    }


def test_unchanged_answer_compiles_to_keep_without_rewriting_it():
    req = packet()
    raw = proposal(req)
    result = json.loads(compile_answers(req, json.dumps(raw)))
    assert result["calls"][0]["revise"] == []
    assert result["calls"][0]["keep"][0]["reason"] == raw["calls"][0]["resolve"][0]["reason"]


def test_changed_answer_compiles_only_with_its_explicit_basis():
    req = packet()
    raw = proposal(req)
    item = raw["calls"][0]["resolve"][0]
    item["statement"] = "A fully supported replacement statement."
    with pytest.raises(ValueError, match="lacks Evidence"):
        compile_answers(req, json.dumps(raw))
    item["basis_evidence_handles"] = [req.context.trigger.evidence_handles[0].token]
    result = json.loads(compile_answers(req, json.dumps(raw)))
    assert result["calls"][0]["revise"] == [{k: v for k, v in item.items() if k != "reason"}]
    assert result["calls"][0]["keep"] == []


def test_cosmetic_and_duplicate_and_unissued_proposals_are_rejected():
    req = packet()
    raw = proposal(req)
    item = raw["calls"][0]["resolve"][0]
    item["statement"] = item["statement"].upper()
    with pytest.raises(ValueError, match="cosmetic"):
        compile_answers(req, json.dumps(raw))
    raw = proposal(req)
    raw["calls"][0]["resolve"] *= 2
    with pytest.raises(ValueError, match="duplicate"):
        compile_answers(req, json.dumps(raw))
    raw = proposal(req)
    raw["calls"][0]["object"] = "unissued"
    with pytest.raises(ValueError, match="unissued"):
        compile_answers(req, json.dumps(raw))


def test_schema_has_single_answer_path_and_preserves_other_operations():
    schema = answer_schema(_strict_output_schema(packet()))
    update = next(
        x
        for x in schema["properties"]["calls"]["items"]["anyOf"]
        if x["properties"]["tool"].get("const") == "update_object_state"
    )
    assert set(update["properties"]) == {"tool", "object", "add", "close", "support", "resolve"}
    assert set(update["required"]) == set(update["properties"])
