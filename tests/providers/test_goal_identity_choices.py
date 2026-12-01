"""Reference correction names the same current typed identities as its resolver."""

import copy

import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_cli import _handle_map, _provider_payload
from fyralis.retrieval import ContextObject
from tests.providers.test_goal_gap_answer import answer, metadata
from tests.providers.test_goal_gap_answer import request as gap_request
from tests.providers.test_goal_next_answer import raw
from tests.providers.test_goal_next_answer import request as next_request
from tests.providers.test_goal_source_prerequisites import NativeSession


@pytest.mark.parametrize("kind", ["Object", "Person"])
def test_goal_correction_labels_every_current_eligible_identity(kind):
    turn = next_request() if kind == "Object" else gap_request()
    person = ContextObject(
        handle=RunHandle(kind=HandleKind.OBJECT, token="unselected-person"),
        kind="person",
        canonical_name="Alex Rivera",
    )
    turn = turn.model_copy(
        update={
            "context": turn.context.model_copy(
                update={
                    "resolved_objects": (*turn.context.resolved_objects, person),
                }
            )
        }
    )
    # Source/body selection stays selective; the resolver also knows this current
    # identity. Correction must not offer an unnamed choice or load its State.
    catalog = _provider_payload(turn)["record_catalog"]["objects"]
    assert person.handle.token not in {row["handle"] for row in catalog}
    assert person.handle.token in _handle_map(turn, HandleKind.OBJECT)
    if kind == "Object":
        output = raw("question")
        output["calls"][0]["goal_next"]["recommendation"]["focus_objects"] = ["unknown"]
    else:
        details = copy.deepcopy(metadata())
        details["conditions"][0]["interventions"] = [
            {
                "person": "unknown",
                "kind": "confirm",
                "reason": "Current timing is unknown.",
                "action": "Confirm issuer timing.",
                "intended_effect": "Clarify timing.",
                "priority": "uncertain",
                "priority_reason": "No urgency is established.",
                "basis_evidence": ["e1"],
            }
        ]
        output = answer(details)
    port = NativeSession(turn)
    tools = CodexCliProvider(
        CodexCliConfig(executable="/providers-disabled/codex")
    )._goal_reasoning_tools(port)
    rejected = tools["submit_goal_reasoning"]({"result": output})
    assert rejected["status"] == "rejected"
    issue = rejected["reference_issue"]
    assert issue["kind"] == kind
    choices = {row["handle"]: row for row in issue["eligible_references"]}
    assert choices[person.handle.token] == {
        "handle": person.handle.token,
        "canonical_name": "Alex Rivera",
        "kind": "person",
    }
    assert all(row["canonical_name"] and row["kind"] for row in choices.values())
    assert not port.accepted
