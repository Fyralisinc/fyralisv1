"""New Person links require original pursuit scope, without inferring role meaning."""

import asyncio
import copy
import json
import subprocess
from pathlib import Path

import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.evidence_navigation import EvidenceNavigation
from fyralis.providers.goal_participation_review import validate_proposal_sources
from fyralis.providers.native_joint_wire import expand
from fyralis.semantic_loop import SemanticToolName, reconciliation_request
from fyralis.semantic_loop.goals import GoalContext, GoalHandle
from tests.providers.test_goal_reconciliation import request as existing_request
from tests.support.draft_edit_choices import assess_fixture_support, draft_choice
from tests.support.native_mcp import client
from tests.support.providers_native_belief_search import native_turn


def proposed(goal, person, *, operation="revise"):
    return {
        "identity_batch": None,
        "response": {
            "kind": "finalize",
            "objects": [],
            "open_investigations": [],
            "investigation_decisions": [],
            "goal_updates": [
                {
                    "operation": operation,
                    "goal": goal.handle.token if operation != "add" else None,
                    "owner": None if operation != "add" else goal.owner.token,
                    "desired_state": goal.desired_state,
                    "standing": goal.standing,
                    "grounded_objects": [h.token for h in goal.grounded_objects],
                    "contextual_objects": [person],
                    "basis_evidence": ["h_trigger"],
                    "inherit_prior_support": operation != "add",
                    "close_reason": None,
                    "reason": (
                        "Person reviewed this pursuit; deployment and capacity remain unknown."
                    ),
                }
            ],
        },
    }


def test_only_new_person_links_to_existing_goals_require_original_delivery():
    req = existing_request(existing=True)
    # Alice is a newly proposed participant here, not the already established owner.
    req = req.model_copy(
        update={"goals": (req.goals[0].model_copy(update={"owner": req.object_catalog[0].object}),)}
    )
    candidate = proposed(req.goals[0], "alice")
    calls = []

    def originals():
        calls.append(True)
        return set()

    assert "issued basis" in validate_proposal_sources(req, candidate, originals)[0]
    assert len(calls) == 1
    assert not validate_proposal_sources(req, candidate, {"e2"})
    for token in ("atlas", "not-issued"):
        # Non-Person or unknown identity is left to normal admission, not guessed.
        assert not validate_proposal_sources(req, proposed(req.goals[0], token), originals)
    assert not validate_proposal_sources(
        req, proposed(req.goals[0], "alice", operation="add"), originals
    )
    retained = req.model_copy(
        update={
            "goals": (
                req.goals[0].model_copy(
                    update={"contextual_objects": (req.object_catalog[1].object,)}
                ),
            )
        }
    )
    assert not validate_proposal_sources(retained, candidate, originals)
    assert len(calls) == 1  # Irrelevant/no-op branches do not rebuild current context.
    candidate["response"]["goal_updates"][0]["grounded_objects"].append("alice")
    candidate["response"]["goal_updates"][0]["contextual_objects"] = []
    assert validate_proposal_sources(req, candidate, set())


def test_existing_goal_owner_is_already_a_participant_without_an_extra_source_read():
    req = existing_request(existing=True)

    def forbidden():
        raise AssertionError("Adding the existing owner to a link set is not a new participant")

    candidate = proposed(req.goals[0], req.goals[0].owner.token)
    assert not validate_proposal_sources(req, candidate, forbidden)
    candidate["response"]["goal_updates"][0]["grounded_objects"].append(req.goals[0].owner.token)
    assert not validate_proposal_sources(req, candidate, forbidden)


@pytest.mark.parametrize("local", ["N1", "S1/N1"])
@pytest.mark.parametrize("reference", ["N1", "S1/N1"])
def test_pending_person_creation_uses_existing_local_reference_contract(local, reference):
    req = existing_request(existing=True)
    candidate = proposed(req.goals[0], reference)
    candidate["identity_batch"] = {
        "sources": [
            {
                "source": "S1",
                "decisions": {
                    "proposals": [
                        {
                            "action": "create",
                            "kind": "person",
                            "local_id": local,
                        }
                    ]
                },
            }
        ]
    }
    assert validate_proposal_sources(req, candidate, set())
    assert not validate_proposal_sources(req, candidate, {"e2"})


def test_original_delivery_is_current_authorized_and_preview_is_not_delivery():
    original = {"handle": "basis", "content": "Opening scope.\n\n" + "Other material.\n" * 220}
    current = {"evidence": [copy.deepcopy(original)]}
    navigation = EvidenceNavigation({"evidence": []}, lambda: current)
    navigation.project({"evidence": {"upsert": current["evidence"]}})
    assert not navigation.delivered_originals()
    navigation.read([{"evidence": "basis", "start": 0, "end": 10}])
    assert navigation.delivered_originals() == {"basis"}
    current["evidence"] = []
    assert not navigation.delivered_originals()
    current["evidence"] = [{**original, "content": "Different source revision."}]
    assert not navigation.delivered_originals()
    current["evidence"] = [original]
    assert navigation.delivered_originals() == {"basis"}
    initial = EvidenceNavigation(current, lambda: current)
    assert initial.delivered_originals() == {"basis"}
    # A cold process must receive the original or reacquire it; receipts are not authority.
    cold = EvidenceNavigation({"evidence": []}, lambda: current)
    assert not cold.delivered_originals()
    cold.read([{"evidence": "basis", "start": 0, "end": 10}])
    assert cold.delivered_originals() == {"basis"}


def native_case():
    turn = native_turn()
    owner = turn.context.resolved_objects[0]
    person = owner.model_copy(
        update={
            "handle": RunHandle(kind=HandleKind.OBJECT, token="h_person"),
            "kind": "person",
            "canonical_name": "Person",
        }
    )
    basis = turn.context.visible_evidence[0].model_copy(
        update={
            "handle": RunHandle(kind=HandleKind.EVIDENCE, token="h_goal_basis"),
            "content": "This pursuit is the EE user fee design. Person is to review it.\n\n"
            + "Unrelated implementation detail.\n" * 110,
        }
    )
    goal = GoalContext(
        handle=GoalHandle(token="goal-existing"),
        owner=owner.handle,
        desired_state="Decide the EE user fee design.",
        grounded_objects=(owner.handle,),
        basis_evidence=(basis.handle,),
        version=1,
    )
    turn = turn.model_copy(
        update={
            "context": turn.context.model_copy(
                update={
                    "resolved_objects": (owner, person),
                    "visible_evidence": tuple(
                        e.model_copy(
                            update={
                                "bound_object_handles": (*e.bound_object_handles, person.handle),
                            }
                        )
                        for e in turn.context.visible_evidence
                    ),
                }
            ),
            "goals": (goal,),
            "allowed_tools": (*turn.allowed_tools, SemanticToolName.UPDATE_GOAL),
        }
    )
    return turn, basis, goal


def test_native_author_explicit_read_correction_completes_same_contact_and_retains_unknown():
    initial, basis, goal = native_case()
    latest = initial
    candidate = proposed(goal, "h_person")
    row = candidate["response"]["goal_updates"][0]
    row.pop("owner")
    row.pop("close_reason")
    admissions, checkpoints, contacts = [], [], []

    def lookup(query):
        nonlocal latest
        latest = initial.model_copy(
            update={
                "context": initial.context.model_copy(
                    update={
                        "visible_evidence": (*initial.context.visible_evidence, basis),
                    }
                ),
                "model_evidence_handles": (*initial.model_evidence_handles, basis.handle),
            }
        )
        return {"goals": []}

    def runner(command, prompt, workspace, timeout, environment, abort):
        contacts.append(prompt)
        packet = json.loads(
            prompt.split("BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN\n")[1].split(
                "\nBELIEF_RECONCILIATION_REQUEST_JSON_END"
            )[0]
        )
        issued_goal = next(g for g in packet["goals"] if g["desired_state"] == goal.desired_state)
        person = next(
            o["handle"] for o in packet["object_catalog"] if o["canonical_name"] == "Person"
        )
        submitted = copy.deepcopy(candidate)
        submitted_row = submitted["response"]["goal_updates"][0]
        submitted_row.update(
            goal=issued_goal["handle"],
            grounded_objects=issued_goal["grounded_objects"],
            contextual_objects=[person],
            basis_evidence=packet["trigger_evidence_handles"],
        )

        async def exercise():
            async with client(command, environment) as sdk:
                rejected = await assess_fixture_support(
                    sdk, await sdk.call_tool("stage_state_changes", {"submission": submitted})
                )
                assert "settled" in rejected.structured_content, rejected
                assert not rejected.structured_content["settled"], rejected
                assert "issued basis" in json.dumps(rejected.structured_content)
                assert not admissions
                found = await sdk.call_tool(
                    "lookup_goals", {"query": {"goal": issued_goal["handle"]}}
                )
                assert not found.is_error
                preview_only = await assess_fixture_support(
                    sdk,
                    await sdk.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {
                                "updates": [],
                            }
                        },
                    ),
                )
                assert not preview_only.structured_content["settled"], preview_only
                read = await sdk.call_tool(
                    "read_evidence",
                    {
                        "reads": [
                            {
                                "evidence": issued_goal["basis_evidence"][0],
                                "part": "full",
                            }
                        ]
                    },
                )
                assert not read.is_error
                corrected = await assess_fixture_support(
                    sdk,
                    await sdk.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {
                                "updates": [],
                            }
                        },
                    ),
                )
                assert corrected.structured_content["settled"], corrected
                return {"result": {"done": True}}

        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps(asyncio.run(exercise()))
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    result = CodexCliProvider(CodexCliConfig(), tool_runner=runner).propose_atomic_joint_batch(
        initial,
        [],
        lambda _: {},
        lambda _: {},
        lambda: latest,
        validate_atomic_joint=lambda value: admissions.append(copy.deepcopy(value)),
        state_checkpoint=checkpoints.append,
        lookup_goals=lookup,
    )
    assert len(contacts) == 1 and len(admissions) == 1
    assert result["response"]["goal_updates"][0]["contextual_objects"] == ["h_person"]
    assert "capacity remain unknown" in result["response"]["goal_updates"][0]["reason"]
    assert expand(checkpoints[-1]["payload"]) == result
    assert reconciliation_request(latest).goals[0].basis_evidence == (basis.handle,)


@pytest.mark.parametrize("targeted", [True, False])
@pytest.mark.parametrize("extra_source", [False, True])
def test_selected_native_correction_receives_existing_goal_basis_and_keeps_unknown(
    targeted, extra_source
):
    initial, basis, goal = native_case()
    extra = basis.model_copy(
        update={
            "handle": RunHandle(kind=HandleKind.EVIDENCE, token="h_additional_role_source"),
            "content": "Person raised a checkpoint review case for the EE design.",
        }
    )
    if extra_source:
        initial = initial.model_copy(
            update={
                "context": initial.context.model_copy(
                    update={
                        "visible_evidence": (*initial.context.visible_evidence, extra),
                    }
                ),
                "model_evidence_handles": (*initial.model_evidence_handles, extra.handle),
            }
        )
    current = initial
    previous = proposed(goal, "h_person")
    previous["response"]["goal_updates"][0]["contextual_objects"] = []
    replacement = proposed(goal, "h_person")["response"]["goal_updates"][0]
    support = (basis, extra) if extra_source else (basis,)
    replacement["basis_evidence"] = [e.handle.token for e in support]
    feedback = {
        "code": "core_goal_participation_gap",
        "targets": [
            {
                "path": "/response/goal_updates/0",
                "kind": "goal_row",
            }
        ],
    }
    if not targeted:
        feedback = {
            "code": "new_context_requires_review",
            "new_state": [],
            "new_goals": [goal.model_dump(mode="json")],
        }
    admissions = []

    def read_contents(handles):
        nonlocal current
        assert set(handles) <= {e.handle.token for e in support}
        current = initial.model_copy(
            update={
                "context": initial.context.model_copy(
                    update={
                        "visible_evidence": (*initial.context.visible_evidence, basis),
                    }
                ),
                "model_evidence_handles": (*initial.model_evidence_handles, basis.handle),
            }
        )
        return {e.handle.token: e.content for e in support if e.handle.token in handles}

    def validate(value):
        from fyralis.providers.goal_wire import parse

        calls, rejection = parse(
            reconciliation_request(current), expand(value)["response"]["goal_updates"]
        )
        assert rejection is None and calls[0].basis_evidence == tuple(e.handle for e in support)
        admissions.append(copy.deepcopy(value))

    def runner(command, prompt, workspace, timeout, environment, abort):
        assert basis.handle not in current.model_evidence_handles
        if extra_source:
            assert extra.handle not in goal.basis_evidence
            assert '"handle":"h_additional_role_source"' not in prompt
        packet = json.loads(
            prompt.split("PROPOSAL_TARGET_REVIEW_JSON_BEGIN\n")[1].split(
                "\nPROPOSAL_TARGET_REVIEW_JSON_END"
            )[0]
        )

        def token(value):
            return value if isinstance(value, str) else value["token"]

        visible_goal = (
            packet["current_goals"][0] if targeted else packet["new_context"]["new_goals"][0]
        )
        basis_ref = token(visible_goal["basis_evidence"][0])
        person_ref = next(
            token(o["object"]) for o in packet["issued_objects"] if o["canonical_name"] == "Person"
        )
        navigation = packet["available_evidence"]
        assert all("preview" in source and "content" not in source for source in navigation)
        extra_ref = next(
            (
                source["handle"]
                for source in navigation
                if "checkpoint review case" in source["preview"]
            ),
            None,
        )
        assert (extra_ref is not None) == extra_source
        support_refs = [basis_ref, *([extra_ref] if extra_source else [])]

        async def exercise():
            async with client(command, environment) as sdk:
                read = await sdk.call_tool(
                    "read_evidence",
                    {
                        "reads": [
                            {"evidence": basis_ref, "part": "full"},
                        ]
                    },
                )
                assert read.structured_content["reads"][0]["passages"][0]["text"] == basis.content
                if extra_source:
                    read = await sdk.call_tool(
                        "read_evidence",
                        {
                            "reads": [
                                {
                                    "evidence": extra_ref,
                                    "part": "full",
                                }
                            ]
                        },
                    )
                    assert (
                        read.structured_content["reads"][0]["passages"][0]["text"] == extra.content
                    )
                draft = (await sdk.call_tool("read_state_draft", {"query": {}})).structured_content
                receipt = await assess_fixture_support(
                    sdk,
                    await sdk.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {
                                "updates": [
                                    {
                                        "target": draft_choice(draft, fields=("desired_state",)),
                                        "fields": {
                                            "contextual_objects": [person_ref],
                                            "basis_evidence": support_refs,
                                        },
                                    }
                                ]
                            }
                        },
                    ),
                )
                assert receipt.structured_content["settled"], receipt
                return {"result": {"done": True}}

        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps(asyncio.run(exercise()))
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    result = CodexCliProvider(CodexCliConfig(), tool_runner=runner).review_atomic_joint_proposal(
        current,
        previous,
        feedback,
        current_turn=lambda: current,
        validate_atomic_joint=validate,
        read_evidence_contents=read_contents,
    )
    assert len(admissions) == 1 and result is not None
    assert result["response"]["goal_updates"][0] == replacement
    assert not previous["response"]["goal_updates"][0]["contextual_objects"]
