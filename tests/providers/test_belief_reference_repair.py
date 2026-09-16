import copy
import json
from pathlib import Path
from types import SimpleNamespace

import jsonschema
import pytest

from fyralis.providers.belief_reference_repair import apply, prepare

FIXTURE = Path(__file__).parent / "fixtures" / "belief_reference_repair"


def context():
    return SimpleNamespace(
        objects=[
            SimpleNamespace(
                object=SimpleNamespace(token=o["object"]),
                beliefs=[
                    SimpleNamespace(
                        belief=SimpleNamespace(token=b["belief"]),
                        topic=b["stable_question"],
                        statement=b["current_answer"],
                    )
                    for b in o["current_beliefs"]
                ],
            )
            for o in json.loads((FIXTURE / "issued.json").read_text())
        ]
    )


def test_saved_rook_response_repair_changes_only_one_reference():
    raw = (FIXTURE / "rejected.json").read_bytes()
    plan = prepare(context(), raw)
    assert len(plan["issues"]) == 1
    issue = plan["issues"][0]
    assert issue["rejected_decision"]["decision"] == "unaffected"
    correct = "olste_2f384dd0bb3750a2eb9770f567a32e7b"
    patch = {"corrections": {"r0": correct}}
    jsonschema.validate(patch, plan["schema"])
    expected = json.loads(raw)
    expected["response"]["objects"][issue["object_index"]]["beliefs"][issue["row_index"]][
        "belief"
    ] = correct
    repaired = apply(raw, plan, json.dumps(patch).encode())
    assert json.loads(repaired) == expected
    assert prepare(context(), repaired) is None


@pytest.mark.parametrize(
    "patch",
    [
        {},
        {"r0": "invented"},
        {"r0": None},
        {"r0": "olste_f7c83f404cdf7e5b981432caa782f232"},
        {"r0": "x", "extra": "rewrite"},
    ],
)
def test_invalid_or_foreign_correction_cannot_change_saved_proposal(patch):
    raw = (FIXTURE / "rejected.json").read_bytes()
    plan = prepare(context(), raw)
    with pytest.raises(ValueError):
        apply(raw, plan, json.dumps({"corrections": patch}).encode())


def test_repair_has_schema_valid_abstention_and_freezes_original_row():
    raw = (FIXTURE / "rejected.json").read_bytes()
    plan = prepare(context(), raw)
    jsonschema.validate({"corrections": None}, plan["schema"])
    changed = copy.deepcopy(json.loads(raw))
    issue = plan["issues"][0]
    changed["response"]["objects"][issue["object_index"]]["beliefs"][issue["row_index"]][
        "decision"
    ] = "current"
    with pytest.raises(ValueError, match="proposal changed"):
        apply(
            json.dumps(changed).encode(),
            plan,
            json.dumps({"corrections": {"r0": plan["choices"]["r0"]["enum"][0]}}).encode(),
        )


def test_removal_reference_uses_same_owner_scoped_repair():
    payload = json.loads((FIXTURE / "rejected.json").read_bytes())
    plan = prepare(context(), json.dumps(payload).encode())
    issue = plan["issues"][0]
    owner = payload["response"]["objects"][issue["object_index"]]
    row = owner["beliefs"].pop(issue["row_index"])
    owner["remove"].append(
        {
            "belief": row["belief"],
            "disposition": "ended",
            "reason": "test",
            "basis_evidence_handles": [],
        }
    )
    raw = json.dumps(payload).encode()
    plan = prepare(context(), raw)
    assert plan["issues"][0]["collection"] == "remove"
    corrected = apply(
        raw,
        plan,
        json.dumps({"corrections": {"r0": "olste_2f384dd0bb3750a2eb9770f567a32e7b"}}).encode(),
    )
    assert prepare(context(), corrected) is None


def test_dynamic_removal_schema_accepts_real_belief_id_namespace():
    from fyralis.providers.codex_cli import _belief_reconciliation_output_schema
    from fyralis.semantic_loop import reconciliation_request
    from tests.support.providers_native_belief_search import native_turn

    schema = _belief_reconciliation_output_schema(
        reconciliation_request(native_turn()), dynamic_identity=True
    )

    def visit(node):
        if isinstance(node, dict):
            props = node.get("properties", {})
            if {"belief", "disposition", "reason"} <= props.keys():
                yield props["belief"]
            for child in node.values():
                yield from visit(child)
        elif isinstance(node, list):
            for child in node:
                yield from visit(child)

    fields = list(visit(schema))
    assert fields
    for field in fields:
        jsonschema.validate("olste_2f384dd0bb3750a2eb9770f567a32e7b", field)
