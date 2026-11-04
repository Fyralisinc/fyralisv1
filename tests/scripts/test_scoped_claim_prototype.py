import copy
import json

import pytest

from fyralis.providers.codex_cli import _parse_transport_response
from scripts.scoped_claim_prototype import assemble, compile_proposal, scoped_schema
from tests.support.scripts_persisted_scope_answer_adapter import packet


def proposal(req):
    target = next(s for s in req.object_local_states if s.entries)
    e = target.entries[0]
    item = dict(
        entry=e.entry.token,
        support_mode="extend",
        epistemic_form="attributed_report",
        reason="The scoped original remains warranted.",
        reconsidered_evidence_handles=[],
        claims=[dict(parts=[dict(kind="assertion", text=e.statement)], basis_evidence_handles=[])],
    )
    return dict(
        calls=[
            dict(
                tool="update_object_state",
                object=target.object_handle.token,
                add=[],
                resolve=[item],
                close=[],
                support=[],
            )
        ]
    )


def test_literal_parts_and_scope_survive_without_another_rewrite():
    claims = [
        dict(
            parts=[
                dict(kind="attribution", text="The report states: "),
                dict(kind="applicability", text="as of its January 8 publication, "),
                dict(kind="assertion", text="no later result was known."),
            ],
            basis_evidence_handles=["e", "e"],
        )
    ]
    text, basis = assemble(claims, {"e"})
    assert text == "The report states: as of its January 8 publication, no later result was known."
    assert basis == ["e"]


def test_exact_existing_answer_is_kept_and_diagnostic_text_does_not_leak():
    req = packet()
    raw = proposal(req)
    out = _parse_transport_response(req, compile_proposal(req, json.dumps(raw)))
    call = out.calls[0]
    assert len(call.keep) == 1 and not call.revise
    assert call.keep[0].reconsidered_evidence_handles == ()


def test_scope_change_becomes_revision_using_issued_basis():
    req = packet()
    raw = proposal(req)
    item = raw["calls"][0]["resolve"][0]
    item["claims"][0]["parts"][0]["text"] = "Project CCCCCC's report has an explicit bounded scope."
    item["claims"][0]["basis_evidence_handles"] = [req.context.trigger.evidence_handles[0].token]
    compiled = json.loads(compile_proposal(req, json.dumps(raw)))
    assert compiled["calls"][0]["revise"][0]["statement"] == item["claims"][0]["parts"][0]["text"]
    assert not compiled["calls"][0]["keep"]


@pytest.mark.parametrize(
    "kind", ["unknown_evidence", "new_without_basis", "duplicate", "owner", "cosmetic"]
)
def test_invalid_proposals_reject_before_any_write(kind):
    req = packet()
    raw = proposal(req)
    item = raw["calls"][0]["resolve"][0]
    if kind == "unknown_evidence":
        item["claims"][0]["basis_evidence_handles"] = ["unissued"]
    if kind == "new_without_basis":
        item["claims"][0]["parts"][0]["text"] = "A new unsupported claim."
    if kind == "duplicate":
        raw["calls"][0]["resolve"].append(copy.deepcopy(item))
    if kind == "owner":
        raw["calls"][0]["object"] = "unissued"
    if kind == "cosmetic":
        item["claims"][0]["parts"][0]["text"] = item["claims"][0]["parts"][0]["text"].upper()
        item["claims"][0]["basis_evidence_handles"] = [
            req.context.trigger.evidence_handles[0].token
        ]
    with pytest.raises(ValueError):
        compile_proposal(req, json.dumps(raw))


def test_retained_component_requires_extend_when_answer_changes():
    claims = [
        dict(parts=[dict(kind="assertion", text="Original fact. ")], basis_evidence_handles=[]),
        dict(parts=[dict(kind="assertion", text="New fact.")], basis_evidence_handles=["e"]),
    ]
    assert (
        assemble(claims, {"e"}, original="Original fact. Old claim.", extend=True)[0]
        == "Original fact. New fact."
    )
    with pytest.raises(ValueError, match="EXTEND"):
        assemble(claims, {"e"}, original="Original fact. Old claim.", extend=False)


def test_scope_permissions_and_other_dispositions_remain_distinct():
    req = packet()
    raw = proposal(req)
    owner = raw["calls"][0]["object"]
    req = req.model_copy(
        update={
            "object_local_states": tuple(
                s.model_copy(update={"write_scope": "referenced_close_only"})
                if s.object_handle.token == owner
                else s
                for s in req.object_local_states
            )
        }
    )
    assert json.loads(compile_proposal(req, json.dumps(raw)))["calls"][0]["keep"]
    item = raw["calls"][0]["resolve"][0]
    item["claims"][0]["parts"][0]["text"] = "Changed meaning."
    item["claims"][0]["basis_evidence_handles"] = [req.context.trigger.evidence_handles[0].token]
    with pytest.raises(ValueError, match="scope"):
        compile_proposal(req, json.dumps(raw))


def test_new_schema_removes_parallel_statement_output():
    schema = scoped_schema(packet())
    update = next(
        s
        for s in schema["properties"]["calls"]["items"]["anyOf"]
        if s["properties"]["tool"].get("const") == "update_object_state"
    )
    props = update["properties"]
    assert set(props) == {"tool", "object", "add", "resolve", "close", "support"}
    assert "statement" not in props["resolve"]["items"]["properties"]
    assert "claims" in props["add"]["items"]["properties"]
    assert "maxItems" not in props["resolve"]


def test_excess_text_is_rejected_without_truncation():
    with pytest.raises(ValueError, match="limit"):
        assemble(
            [dict(parts=[dict(kind="assertion", text="x" * 1981)], basis_evidence_handles=["e"])],
            {"e"},
        )


def test_new_direct_owner_without_existing_state_accepts_grounded_add():
    from pathlib import Path

    from fyralis.semantic_loop import SemanticTurnRequest

    row = json.loads(Path("benchmarks/scoped_claims_v1/original-01.json").read_text())
    req = SemanticTurnRequest.model_validate_json(json.dumps(row["request"]), strict=False)
    target = req.object_state_target_handles[0].token
    evidence = next(
        e
        for e in req.context.visible_evidence
        if any(h.token == target for h in e.bound_object_handles)
    )
    raw = dict(
        calls=[
            dict(
                tool="update_object_state",
                object=target,
                resolve=[],
                support=[],
                close=[],
                add=[
                    dict(
                        dimension="First material question",
                        epistemic_form="attributed_report",
                        claims=[
                            dict(
                                parts=[
                                    dict(
                                        kind="assertion",
                                        text="The issued owner has a reported fact.",
                                    )
                                ],
                                basis_evidence_handles=[evidence.handle.token],
                            )
                        ],
                    )
                ],
            )
        ]
    )
    out = json.loads(compile_proposal(req, json.dumps(raw)))
    assert out["calls"][0]["add"][0]["statement"] == "The issued owner has a reported fact."
