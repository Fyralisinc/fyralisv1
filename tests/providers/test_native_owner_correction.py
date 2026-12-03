"""An issued owner correction preserves sibling State through native cold recovery."""

import asyncio
import copy
import json
import subprocess
from pathlib import Path

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.native_joint_repair import check_candidate_scope
from fyralis.semantic_loop import reconciliation_request
from tests.providers.test_atomic_joint_contract import _issued_fixture
from tests.support.draft_edit_choices import draft_choice
from tests.support.native_mcp import client
from tests.support.providers_shared_identity_core import final


def owner_case():
    shared = _issued_fixture()
    first = shared.turn.context.resolved_objects[0]
    sibling = first.model_copy(
        update={
            "handle": first.handle.model_copy(update={"token": "h_sibling"}),
            "canonical_name": "Sibling project",
        }
    )
    evidence = shared.turn.context.visible_evidence[0]
    shared.turn = shared.turn.model_copy(
        update={
            "object_state_target_handles": (first.handle, sibling.handle),
            "context": shared.turn.context.model_copy(
                update={
                    "resolved_objects": (first, sibling),
                    "visible_evidence": (
                        evidence.model_copy(
                            update={
                                "bound_object_handles": (first.handle, sibling.handle),
                            }
                        ),
                    ),
                }
            ),
        }
    )
    assert tuple(item.object for item in reconciliation_request(shared.turn).objects) == (
        first.handle,
        sibling.handle,
    )
    previous = {"identity_batch": None, **final("unissued_owner")}
    sibling_row = copy.deepcopy(previous["response"]["objects"][0])
    sibling_row["object"] = "h_sibling"
    sibling_row["beliefs"][0].update(
        stable_question="What is the sibling constraint?", current_answer="Keep the sibling detail."
    )
    previous["response"]["objects"].append(sibling_row)
    feedback = {
        "code": "joint_response_invalid",
        "targets": [
            {"path": "/response/objects/0/object", "kind": "object_owner"},
        ],
    }
    return shared, previous, feedback


def test_native_wrong_owner_correction_keeps_sibling_after_remove_append_and_cold_replay():
    shared, previous, feedback = owner_case()
    checkpoints, validated = [], []

    def invoke(recover=False):
        def runner(command, prompt, workspace, timeout, environment, abort=None):
            async def interact():
                async with client(command, environment) as sdk:
                    draft = (
                        await sdk.call_tool("read_state_draft", {"query": {}})
                    ).structured_content
                    if recover:
                        edits = {"updates": []}
                    else:
                        start = prompt.index("PROPOSAL_TARGET_REVIEW_JSON_BEGIN\n")
                        packet = json.loads(
                            prompt[start:]
                            .split("\n", 1)[1]
                            .split("\nPROPOSAL_TARGET_REVIEW_JSON_END", 1)[0]
                        )
                        owner = next(
                            row["object"]
                            for row in packet["issued_objects"]
                            if row["canonical_name"] == "Project Lantern"
                        )
                        owner = owner["token"] if isinstance(owner, dict) else owner
                        wrong = copy.deepcopy(draft["submission"]["response"]["objects"][0])
                        wrong["object"] = owner
                        target = next(
                            row["target"]
                            for row in draft["edit_targets"]
                            if row["kind"] == "fields"
                            and {"object", "beliefs"} <= set(row.get("fields", ()))
                            and "owner_name" not in row
                        )
                        edits = {
                            "removals": [target],
                            "additions": [
                                {
                                    "target": draft_choice(
                                        draft, kind="collection", label="objects"
                                    ),
                                    "value": wrong,
                                }
                            ],
                        }
                    receipt = await sdk.call_tool("amend_state_changes", {"amendment": edits})
                    assert receipt.structured_content["settled"], receipt.structured_content
                    return {"result": {"done": True}}

            Path(command[command.index("--output-last-message") + 1]).write_text(
                json.dumps(asyncio.run(interact()))
            )
            return subprocess.CompletedProcess(command, 0, "", "")

        return CodexCliProvider(CodexCliConfig(), tool_runner=runner).review_atomic_joint_proposal(
            shared.turn,
            previous,
            feedback,
            current_turn=lambda: shared.turn,
            validate_atomic_joint=lambda payload: validated.append(copy.deepcopy(payload)),
            state_checkpoint=checkpoints.append,
            restored_state=copy.deepcopy(checkpoints[-1]) if recover else None,
        )

    corrected = invoke()
    assert corrected["response"]["objects"][0] == previous["response"]["objects"][1]
    assert corrected["response"]["objects"][1] == {
        **previous["response"]["objects"][0],
        "object": "h_created_1",
    }
    assert invoke(recover=True) == corrected
    assert len(validated) == 2


def test_owner_scope_alignment_rejects_changed_sibling_and_changed_selected_state():
    _, previous, feedback = owner_case()
    corrected = copy.deepcopy(previous)
    selected = corrected["response"]["objects"].pop(0)
    selected["object"] = "h_created_1"
    corrected["response"]["objects"].append(selected)
    for index in (0, 1):
        invalid = copy.deepcopy(corrected)
        invalid["response"]["objects"][index]["beliefs"][0]["current_answer"] = "Unauthorized"
        with pytest.raises(ValueError, match="unselected sibling"):
            check_candidate_scope(
                previous, invalid, feedback=feedback, readable_evidence={"h_trigger"}
            )
    invalid = copy.deepcopy(corrected)
    invalid["response"]["objects"][0]["object"] = "h_unrelated"
    with pytest.raises(ValueError, match="unselected sibling"):
        check_candidate_scope(previous, invalid, feedback=feedback, readable_evidence={"h_trigger"})
    changed = copy.deepcopy(corrected)
    changed["response"]["objects"][1]["beliefs"][0]["current_answer"] = "Explicit revision"
    combined = {
        **feedback,
        "targets": [
            *feedback["targets"],
            {
                "path": "/response/objects/0/beliefs/0",
                "kind": "state_belief",
            },
        ],
    }
    check_candidate_scope(previous, changed, feedback=combined, readable_evidence={"h_trigger"})


@pytest.mark.parametrize(
    "kind",
    [
        "state_belief",
        "state_remove",
        "object_row",
        "opening_row",
        "investigation_decision_row",
        "identity_mention",
        "identity_proposal",
    ],
)
def test_selected_structural_correction_uses_semantic_rows_and_preserves_unselected_fields(kind):
    previous = {"identity_batch": None, **final()}
    owner = previous["response"]["objects"][0]
    if kind in {"state_belief", "state_remove", "object_row"}:
        field = "remove" if kind == "state_remove" else "beliefs"
        first = copy.deepcopy(owner["beliefs"][0])
        sibling = {**first, "belief": "olste_sibling", "stable_question": "Sibling?"}
        owner[field] = [first, sibling]
        corrected = {**first, "belief": "olste_existing", "stable_question": None}
        parent = f"/response/objects/0/{field}"
        path = "/response/objects/0" if kind == "object_row" else parent + "/0"
    elif kind == "opening_row":
        first = {
            "question": "What blocks access?",
            "resolution_need": "A decision",
            "novelty_reason": "Old",
            "seed_evidence_handles": ["h_trigger"],
        }
        sibling = {**first, "question": "Sibling?"}
        corrected = {**first, "novelty_reason": "Source explains a separate decision"}
        parent = "/response/open_investigations"
        previous["response"]["open_investigations"] = [first, sibling]
        path = parent + "/0"
    elif kind == "investigation_decision_row":
        first = {
            "investigation": "i_one",
            "disposition": "continue",
            "reason": "Old",
            "evidence_handles": ["h_trigger"],
        }
        sibling = {**first, "investigation": "i_sibling"}
        corrected = {**first, "reason": "Explicit source-backed correction"}
        parent = "/response/investigation_decisions"
        previous["response"]["investigation_decisions"] = [first, sibling]
        path = parent + "/0"
    else:
        first = {
            "action": "unresolved",
            "mention": {"text": "Lantern", "quote": None, "occurrence": None},
            "reason": "Old",
        }
        sibling = {**first, "mention": {**first["mention"], "text": "Sibling"}}
        corrected = {**first, "mention": {**first["mention"], "quote": "Project Lantern"}}
        previous["identity_batch"] = {
            "sources": [
                {
                    "source": "S1",
                    "decisions": {
                        "proposals": [first, sibling],
                    },
                }
            ],
            "finish": True,
        }
        parent = "/identity_batch/sources/0/decisions/proposals"
        path = parent + "/0" + ("/mention" if kind == "identity_mention" else "")
    from fyralis.providers.native_joint_repair import target_value

    candidate = copy.deepcopy(previous)
    target_value(candidate, parent)[:] = [sibling, corrected]
    feedback = {"targets": [{"path": path, "kind": kind}]}
    check_candidate_scope(previous, candidate, feedback=feedback, readable_evidence={"h_trigger"})
    invalid = copy.deepcopy(candidate)
    target_value(invalid, parent)[0]["unexpected"] = "Unselected change"
    with pytest.raises(ValueError, match=r"unselected sibling|sibling State decisions"):
        check_candidate_scope(previous, invalid, feedback=feedback, readable_evidence={"h_trigger"})
