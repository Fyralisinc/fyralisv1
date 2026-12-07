"""Complete native decision basis is shown once; no partial review confers approval."""

import hashlib
import json
from datetime import timedelta

import pytest
from fyralis_whatsapp.rendering import render_workspace_decision

from fyralis.app.whatsapp_questions import OVERSIZED_ANSWER_REPLY
from fyralis.execution import WorkInput, decision_review_basis
from fyralis.execution.contracts import WorkWait
from fyralis.execution.decisions import decision_prompt
from fyralis.foundation import AccessLabel
from fyralis.tools import canonical_json
from tests.execution.test_required_decisions import guarded_frame, requirement
from tests.tools.test_dispatch import NOW, P, request


def waiting_frame(content='{"ItemCode":"A-1","ItemName":"Exact selected स्रोत"}'):
    original = guarded_frame()
    item = WorkInput(
        key="source",
        kind="evidence",
        reference="native-sap-evidence",
        version=hashlib.sha256(content.encode()).hexdigest(),
        content_json=content,
        access=AccessLabel(tenant_id=P.tenant_id),
    )
    original = original.model_copy(update={"inputs": (item,)})
    prompt = decision_prompt(original, requirement(), NOW)
    assert prompt is not None
    return original.model_copy(
        update={
            "status": "waiting",
            "wait": WorkWait(
                key="native-decision",
                reason="human_decision",
                question=requirement().question,
                expires_at=prompt.expires_at,
                decision=prompt,
            ),
        }
    )


def test_complete_review_matches_original_native_digest_and_action_without_history_duplication():
    frame = waiting_frame()
    basis = decision_review_basis(frame)
    assert basis is not None
    assert (
        hashlib.sha256(canonical_json(basis).encode()).hexdigest()
        == frame.wait.decision.basis_digest
    )
    rendered = render_workspace_decision(
        {
            "operation": "work.read",
            "result": {"work": json.loads(frame.model_dump_json()), "last_reply": None},
        }
    )
    assert rendered != OVERSIZED_ANSWER_REPLY
    assert canonical_json(basis) in rendered
    assert frame.wait.decision.basis_digest in rendered
    assert frame.inputs[0].reference in rendered and frame.inputs[0].version in rendered
    shown_basis = json.loads(
        rendered.split("Complete native review basis:\n", 1)[1].split("\nTo approve", 1)[0]
    )
    assert shown_basis["action"] == frame.pending.model_dump(mode="json")
    command = json.loads(rendered.split("/workspace work.control ", 1)[1])
    assert command == {
        "work_id": frame.request.command_id,
        "expected_version": frame.version,
        "kind": "reply",
        "wait_key": frame.wait.key,
        "decision": {"choice": "approve", "basis_digest": frame.wait.decision.basis_digest},
    }


@pytest.mark.parametrize(
    "changed", ["digest", "action", "result", "invalidated", "labels", "expiry"]
)
def test_stale_or_forged_basis_is_not_presented_as_current_review(changed):
    frame = waiting_frame()
    if changed == "digest":
        frame = frame.model_copy(
            update={
                "wait": frame.wait.model_copy(
                    update={
                        "decision": frame.wait.decision.model_copy(
                            update={"basis_digest": "f" * 64}
                        )
                    }
                )
            }
        )
    elif changed == "action":
        frame = frame.model_copy(
            update={
                "pending": request('{"resource_id":"other","count":1}', command="delivery-action")
            }
        )
    elif changed == "result":
        frame = frame.model_copy(
            update={
                "results": (frame.results[0].model_copy(update={"data_json": '{"changed":true}'}),)
            }
        )
    elif changed == "invalidated":
        frame = frame.model_copy(update={"invalidated_commands": (frame.results[0].command_id,)})
    elif changed == "labels":
        frame = frame.model_copy(
            update={
                "inputs": (
                    frame.inputs[0].model_copy(
                        update={
                            "access": AccessLabel(
                                tenant_id=P.tenant_id,
                                required_compartments=frozenset({"newly-protected"}),
                            )
                        }
                    ),
                )
            }
        )
    else:
        frame = frame.model_copy(
            update={
                "request": frame.request.model_copy(update={"deadline": NOW + timedelta(minutes=1)})
            }
        )
    assert decision_review_basis(frame) is None


def test_oversized_complete_basis_refuses_without_partial_action_or_digest():
    frame = waiting_frame(json.dumps({"ItemCode": "A-1", "ItemName": "large exact source " * 700}))
    rendered = render_workspace_decision(
        {
            "operation": "work.read",
            "result": {"work": json.loads(frame.model_dump_json()), "last_reply": None},
        }
    )
    assert rendered == OVERSIZED_ANSWER_REPLY
    assert frame.wait.decision.basis_digest not in rendered
    assert "/workspace work.control" not in rendered
