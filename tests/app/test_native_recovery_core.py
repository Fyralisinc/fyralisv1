"""One native atomic correction updates several Goals and recovers without providers."""

import asyncio
import copy
import json
import subprocess
from pathlib import Path

import jsonschema
import pytest

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import RunId
from fyralis.objects import ObjectKind
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.goal_participation_review import feedback
from fyralis.providers.native_joint_repair import apply_targets
from fyralis.semantic_loop import GoalOperation, RunCapability, reconciliation_request
from tests.retrieval.conftest import bind_objects, register_object
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.draft_edit_choices import assess_fixture_support, draft_choice
from tests.support.native_mcp import client, reference_choices, short_context
from tests.support.providers_shared_identity_core import final
from tests.support.semantic_loop_object_states import _start_run


class ForbiddenReviewer(CodexCliProvider):
    requires_core_goal_participation_review = True

    def review_core_goal_participation(self, *_args, **_kwargs):
        raise AssertionError("Independent Goal reviewer is retired")


SOURCE = (
    "Project Lantern will approve its design, check compatibility and plan capacity. "
    "Maya and Owen jointly review the design. Maya signs compatibility. Owen plans capacity."
)


def test_mixed_goal_replacement_and_multiple_appends_preserve_siblings_in_either_order():
    # Historical correction codecs remain readable; they are not active reviewer transport.
    def row(goal):
        return {
            "operation": "revise",
            "goal": goal,
            "owner": None,
            "standing": "inferred",
            "desired_state": goal + " outcome",
            "basis_evidence": ["E1"],
            "contextual_objects": [],
            "grounded_objects": ["O1"],
            "inherit_prior_support": True,
            "close_reason": None,
            "reason": "Source roles.",
        }

    previous = {
        "identity_batch": None,
        "response": {
            "goal_updates": [row("G0")],
            "objects": [{"preserve": "independent State"}],
        },
    }
    inputs = {
        "trigger_evidence": ["E1"],
        "evidence": [{"handle": "E1", "content": SOURCE}],
        "proposal": previous,
        "current_goals": [
            {
                "handle": g,
                "owner": "O1",
                "standing": "inferred",
                "close_reason": None,
                "desired_state": g + " outcome",
            }
            for g in ("G0", "G1", "G2")
        ],
    }
    gaps = [
        {
            "goal_index": 0 if g == "G0" else 1,
            "goal": g,
            "evidence": "E1",
            "quote": "Maya signs compatibility.",
            "reason": "Source-backed participant.",
        }
        for g in ("G0", "G1", "G2")
    ]
    selected = feedback(inputs, {"complete": False, "reviewed_evidence": ["E1"], "gaps": gaps})
    edits = [
        {
            "path": "/response/goal_updates/0",
            "replacement": row("G0") | {"contextual_objects": ["O2"]},
        },
        {"path": "/response/goal_updates", "replacement": [row("G1"), row("G2")]},
    ]
    for order in (edits, list(reversed(edits))):
        result = apply_targets(
            previous,
            {"full_repair_required": False, "edits": order},
            feedback=selected,
            readable_evidence={"E1"},
        )
        assert result["response"]["goal_updates"][0]["contextual_objects"] == ["O2"]
        assert len(result["response"]["goal_updates"]) == 3
        assert result["response"]["objects"] == previous["response"]["objects"]
        assert result["identity_batch"] == previous["identity_batch"]
    for bad in (
        [row("G1")],
        [row("G1"), row("G1")],
        [row("G1"), row("unissued")],
        [row("G1") | {"desired_state": "Changed pursuit"}, row("G2")],
        [row("G1") | {"basis_evidence": ["unread"]}, row("G2")],
    ):
        with pytest.raises(ValueError):
            apply_targets(
                previous,
                {
                    "full_repair_required": False,
                    "edits": [{"path": "/response/goal_updates", "replacement": bad}],
                },
                feedback=selected,
                readable_evidence={"E1"},
            )


def test_lifecycle_context_and_multi_goal_targets_are_explicit():
    # Preserve historical feedback validation without dispatching a reviewer.
    inputs = {
        "trigger_evidence": ["E1"],
        "evidence": [{"handle": "E1", "content": SOURCE}],
        "proposal": {"response": {"goal_updates": []}},
        "current_goals": [
            {"handle": "G1", "close_reason": "invalidated"},
            {"handle": "G2", "close_reason": "superseded", "superseded_by": "G3"},
        ],
    }
    for goal in ("G1", "G2", "unissued"):
        with pytest.raises(ValueError, match=r"invalidated|issued"):
            feedback(
                inputs,
                {
                    "complete": False,
                    "reviewed_evidence": ["E1"],
                    "gaps": [
                        {
                            "goal_index": 0,
                            "goal": goal,
                            "evidence": "E1",
                            "quote": "Maya signs compatibility.",
                            "reason": "Missing approval participant.",
                        }
                    ],
                },
            )


@pytest.mark.parametrize("lost_ack", (False, True))
def test_three_goal_correction_publishes_and_fresh_forbidden_provider_replays(
    connection_factory, tenant, lost_ack
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    project = register_object(app.objects, tenant, "Project Lantern", "lantern")
    maya = register_object(app.objects, tenant, "Maya", "maya", kind=ObjectKind.PERSON)
    owen = register_object(app.objects, tenant, "Owen", "owen", kind=ObjectKind.PERSON)
    source = app.evidence.get(tenant, ids[0], viewer)
    bind_objects(app.objects, source, (project, maya, owen), viewer)
    context = _start_run(app.retrieval, app.journal, tenant, viewer, source, "seed-three-goals")
    operations = tuple(
        GoalOperation(
            goal_id="goal-" + name,
            operation="add",
            ordinal=i,
            expected_version=0,
            owner_object_id=project.object_id,
            desired_state=desired,
            standing="inferred",
            grounded_object_ids=(project.object_id,),
            operation_evidence_ids=ids,
            supporting_evidence_ids=ids,
            reason="Three explicit distinct scoped outcomes.",
            access_scope_digest=context.snapshot.access_scope_digest,
        )
        for i, (name, desired) in enumerate(
            (
                ("design", "Approve Project Lantern's design."),
                ("compatibility", "Check Project Lantern compatibility."),
                ("capacity", "Plan Project Lantern capacity."),
            ),
            1,
        )
    )
    app.goals.apply(
        tenant, RunId("seed-three-goals"), viewer, operations, expected_publication_sequence=0
    )

    class Model(ForbiddenReviewer):
        def __init__(self):
            super().__init__(CodexCliConfig(), tool_runner=self.transport)
            self.stages = []

        def propose_atomic_joint_batch(self, request, *args, **kwargs):
            self.context = short_context(
                reconciliation_request(request, identity_pending=True), args[0]
            )
            return super().propose_atomic_joint_batch(request, *args, **kwargs)

        def transport(self, command, prompt, workspace, timeout, environment, abort=None):
            assert "NATIVE RUNTIME BINDING (atomic-joint-v3-acquisition)" in prompt
            self.stages.append("author")
            assert self.stages == ["author"], "No semantic reviewer or correcting author contact"
            schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
            people = {
                o.canonical_name: o.object.token
                for o in self.context.object_catalog
                if o.kind == "person"
            }
            assert len(self.context.goals) == 3
            rows = []
            for goal in self.context.goals:
                assert goal.version == 1 and goal.status == "active"
                names = (
                    ["Maya", "Owen"]
                    if "design" in goal.desired_state
                    else ["Maya"]
                    if "compatibility" in goal.desired_state
                    else ["Owen"]
                )
                rows.append(
                    {
                        "operation": "revise",
                        "goal": goal.handle.token,
                        "desired_state": goal.desired_state,
                        "standing": goal.standing,
                        "grounded_objects": [h.token for h in goal.grounded_objects],
                        "contextual_objects": [people[n] for n in names],
                        "basis_evidence": [self.context.trigger_evidence_handles[0].token],
                        "inherit_prior_support": True,
                        "reason": "Preserve the exact source-backed review roles.",
                    }
                )
            proposal = {
                "identity_batch": None,
                "response": {
                    "kind": "finalize",
                    "objects": [],
                    "open_investigations": [],
                    "investigation_decisions": [],
                    "goal_updates": rows,
                },
            }

            async def stage():
                async with client(command, environment) as sdk:
                    tools = {tool.name for tool in (await sdk.list_tools()).tools}
                    assert "submit_core_goal_participation" not in tools
                    mistaken = copy.deepcopy(proposal)
                    mistaken["response"]["goal_updates"][0]["goal"] = "goal-typo-not-issued"
                    rejected = (
                        await assess_fixture_support(
                            sdk,
                            await sdk.call_tool("stage_state_changes", {"submission": mistaken}),
                        )
                    ).structured_content
                    assert rejected["code"] == "unissued_reference", rejected
                    # Unknown choices are refused at the wire, before a draft exists.
                    # An issued Object in a Goal position exercises the separate
                    # canonical draft precheck and explicit amendment path.
                    mistaken["response"]["goal_updates"][0]["goal"] = self.context.object_catalog[
                        0
                    ].object.token
                    rejected = (
                        await assess_fixture_support(
                            sdk,
                            await sdk.call_tool("stage_state_changes", {"submission": mistaken}),
                        )
                    ).structured_content
                    assert not rejected["settled"] and "goal" in str(rejected).lower(), rejected
                    # Complete the ordinary mechanical feedback loop within this author.
                    receipt = (
                        await assess_fixture_support(
                            sdk,
                            await sdk.call_tool(
                                "amend_state_changes",
                                {
                                    "amendment": {
                                        "removals": [
                                            draft_choice(
                                                rejected,
                                                fields=("desired_state",),
                                                goal=self.context.object_catalog[0].object.token,
                                            )
                                        ],
                                        "additions": [
                                            {
                                                "target": draft_choice(
                                                    rejected,
                                                    kind="collection",
                                                    label="goal_updates",
                                                ),
                                                "value": rows[0],
                                            }
                                        ],
                                    }
                                },
                            ),
                        )
                    ).structured_content
                    assert receipt["settled"], receipt
                    invalid_sibling = (
                        await assess_fixture_support(
                            sdk,
                            await sdk.call_tool(
                                "amend_state_changes",
                                {
                                    "amendment": {
                                        "additions": [
                                            {
                                                "target": draft_choice(
                                                    receipt,
                                                    kind="collection",
                                                    label="objects",
                                                ),
                                                "value": {
                                                    "object": "unissued_sibling",
                                                    "beliefs": [],
                                                    "remove": [],
                                                },
                                            }
                                        ],
                                    }
                                },
                            ),
                        )
                    ).structured_content
                    assert invalid_sibling["code"] == "unissued_reference", invalid_sibling
                    sibling = (
                        await assess_fixture_support(
                            sdk,
                            await sdk.call_tool(
                                "amend_state_changes",
                                {
                                    "amendment": {
                                        "additions": [
                                            {
                                                "target": draft_choice(
                                                    receipt,
                                                    kind="collection",
                                                    label="objects",
                                                ),
                                                "value": {
                                                    "object": rows[0]["goal"],
                                                    "beliefs": [],
                                                    "remove": [],
                                                },
                                            }
                                        ],
                                    }
                                },
                            ),
                        )
                    ).structured_content
                    assert not sibling["settled"]
                    assert sibling["admission_errors"] == [
                        "State owner is not an issued Object or joint creation"
                    ]
                    restored = (
                        await assess_fixture_support(
                            sdk,
                            await sdk.call_tool(
                                "amend_state_changes",
                                {
                                    "amendment": {
                                        "removals": [
                                            draft_choice(
                                                sibling,
                                                fields=("beliefs", "remove"),
                                                owner=rows[0]["goal"],
                                            )
                                        ],
                                    }
                                },
                            ),
                        )
                    ).structured_content
                    assert restored["settled"], restored
                    return {"result": {"done": True}}

            result = asyncio.run(stage())
            jsonschema.validate(result, schema)
            Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(result))
            return subprocess.CompletedProcess(command, 0, "", "")

    model = Model()

    def fault(stage):
        if lost_ack and stage == "after_batch_receipt":
            raise RuntimeError("Lost publication acknowledgment")

    runner = SharedIdentityBatchRunner(app, model, CONFIG, fault=fault)
    if lost_ack:
        with pytest.raises(RuntimeError, match="Lost publication"):
            runner.run(viewer, ids)
        with connection_factory() as c:
            assert c.execute("SELECT count(*) FROM semantic_runs.goal_versions").fetchone() == (3,)
    else:
        assert runner.run(viewer, ids).acknowledged
    assert model.stages == ["author"]

    def forbidden(*args, **kwargs):
        raise AssertionError("Accepted draft and published receipts must not reexecute")

    cold = ForbiddenReviewer(CodexCliConfig(), runner=forbidden, tool_runner=forbidden)
    recovered = SharedIdentityBatchRunner(app, cold, CONFIG)
    assert recovered.run(viewer, ids).acknowledged
    assert recovered.run(viewer, ids).replayed
    snapshot = app.retrieval.freeze_snapshot(tenant, viewer, RunId("inspect-correction"))
    heads = app.goals.load(tenant, viewer, snapshot, object_ids=(project.object_id,)).goals
    assert len(heads) == 3 and all(g.version == 2 and g.status == "active" for g in heads)
    by_id = {g.goal_id: set(g.contextual_object_ids) for g in heads}
    assert by_id == {
        "goal-design": {maya.object_id, owen.object_id},
        "goal-compatibility": {maya.object_id},
        "goal-capacity": {owen.object_id},
    }
    assert [g.desired_state for g in sorted(heads, key=lambda g: g.goal_id)] == [
        op.desired_state for op in sorted(operations, key=lambda op: op.goal_id)
    ]
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM semantic_runs.goal_versions").fetchone() == (6,)


def test_late_identity_context_corrects_in_same_native_author_and_replays(
    connection_factory, tenant, monkeypatch
):
    from fyralis.app.shared_identity_batch import _BatchSession
    from tests.app.test_atomic_joint_validator import SOURCE as FIRST
    from tests.app.test_atomic_joint_validator import AtomicProposalModel
    from tests.evidence.conftest import candidate
    from tests.support.app_shared_identity_batch import counts

    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (FIRST,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    assert (
        SharedIdentityBatchRunner(app, AtomicProposalModel(), CONFIG).run(viewer, ids).acknowledged
    )
    later = candidate(
        tenant,
        "decisions",
        "late-context",
        "1",
        order=2,
        content="Project Lantern's delivery milestone moved to August 9.",
    )
    later = later.model_copy(
        update={"attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)}
    )
    source = app.evidence.append_for_identity(later, "held:late-context").evidence
    before = counts(connection_factory)
    turn, apply = _BatchSession.turn, _BatchSession.apply
    exposed = False

    def initial_miss(session):
        result = turn(session)
        if not exposed and not session.ready:
            result = result.model_copy(
                update={
                    "object_local_states": tuple(
                        o.model_copy(update={"entries": ()}) for o in result.object_local_states
                    ),
                    "required_state_review_entry_handles": (),
                }
            )
            # The injected delivery must match the session's issued-view bookkeeping.
            session._delivered_turn = result
        return result

    def identity_context(session, decisions, **kwargs):
        nonlocal exposed
        result = apply(session, decisions, **kwargs)
        exposed = bool(result.get("state_ready"))
        return result

    monkeypatch.setattr(_BatchSession, "turn", initial_miss)
    monkeypatch.setattr(_BatchSession, "apply", identity_context)

    class Model(ForbiddenReviewer):
        def __init__(self):
            super().__init__(
                CodexCliConfig(),
                tool_runner=self.transport,
                runner=lambda c, p, w, t: self.transport(c, p, w, t, {}),
            )
            self.calls = 0

        def propose_atomic_joint_batch(self, request, sources, *args, **kwargs):
            projected = reconciliation_request(request, identity_pending=True)
            self.context = short_context(projected, sources)
            assert all(not o.beliefs for o in self.context.objects)
            self.cards = reference_choices(projected, sources).display(sources)
            return super().propose_atomic_joint_batch(request, sources, *args, **kwargs)

        def review_atomic_joint_proposal(self, request, previous, feedback, **options):
            # The deliberately hidden State becomes visible only after the actual
            # writer starts. It rolls back before this bounded author correction.
            assert feedback["code"] == "new_context_requires_review", feedback
            assert len(feedback["new_state"]) == 1
            assert counts(connection_factory)[:2] == before[:2]
            return super().review_atomic_joint_proposal(request, previous, feedback, **options)

        def transport(self, command, prompt, workspace, timeout, environment, abort=None):
            self.calls += 1
            if "NATIVE RUNTIME BINDING (atomic-joint-v3-acquisition)" in prompt:
                owner = next(
                    o.object.token
                    for o in self.context.object_catalog
                    if o.canonical_name == "Project Lantern"
                )
                link = next(c for c in self.cards[0]["candidate_links"] if c.get("object") == owner)
                proposal = {
                    "identity_batch": {
                        "sources": [
                            {
                                "source": "S1",
                                "decisions": {
                                    "proposals": [
                                        {
                                            "action": "match",
                                            "mention": {
                                                "text": "Project Lantern",
                                                "passage": self.cards[0]["passages"][0]["handle"],
                                            },
                                            "targets": [link["selector"]],
                                            "reason": "The same continuing project.",
                                        }
                                    ],
                                },
                            }
                        ],
                    },
                    **final(owner),
                }
                response = proposal["response"]
                response.pop("investigation_assessment")
                response.pop("no_change_evidence_handles")
                response["goal_updates"] = []
                row = response["objects"][0]["beliefs"][0]
                row.update(
                    current_answer="Project Lantern's delivery milestone is August 9.",
                    basis_evidence_handles=[self.context.trigger_evidence_handles[0].token],
                    contextual_objects=[],
                )
                row.pop("belief")
                row.pop("inherit_prior_support")

                async def exercise():
                    async with client(command, environment) as sdk:
                        packet = (
                            await assess_fixture_support(
                                sdk,
                                await sdk.call_tool(
                                    "stage_state_changes", {"submission": proposal}
                                ),
                            )
                        ).structured_content
                        assert not packet.get("issues"), packet.get("issues")
                        assert packet["settled"], packet
                        assert counts(connection_factory)[:2] == before[:2]
                        return {"result": {"done": True}}

                result = asyncio.run(exercise())
            elif "CURRENT_DRAFT_JSON" in prompt:
                assert self.calls == 2
                payload = json.loads(
                    prompt.split("PROPOSAL_TARGET_REVIEW_JSON_BEGIN\n")[1].split(
                        "\nPROPOSAL_TARGET_REVIEW_JSON_END"
                    )[0]
                )
                assert payload["new_context"]["code"] == "new_context_requires_review"
                assert len(payload["new_context"]["new_state"]) == 1

                async def correct():
                    async with client(command, environment) as sdk:
                        saved = (
                            await sdk.call_tool("read_state_draft", {"query": {}})
                        ).structured_content
                        row_target = draft_choice(saved, fields=("current_answer",))
                        row = copy.deepcopy(
                            saved["submission"]["response"]["objects"][0]["beliefs"][0]
                        )
                        row.update(
                            belief=payload["new_context"]["new_state"][0]["belief"]["token"],
                            inherit_prior_support=False,
                        )
                        row.pop("stable_question", None)
                        packet = (
                            await assess_fixture_support(
                                sdk,
                                await sdk.call_tool(
                                    "amend_state_changes",
                                    {
                                        "amendment": {
                                            "removals": [row_target],
                                            "additions": [
                                                {
                                                    "target": draft_choice(
                                                        saved,
                                                        kind="collection",
                                                        label="beliefs",
                                                    ),
                                                    "value": row,
                                                }
                                            ],
                                        }
                                    },
                                ),
                            )
                        ).structured_content
                        assert packet["settled"], packet
                        assert counts(connection_factory)[:2] == before[:2]
                        return {"result": {"done": True}}

                result = asyncio.run(correct())
            else:
                raise AssertionError("Unexpected independent review/correction contact")
            Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(result))
            return subprocess.CompletedProcess(command, 0, "", "")

    model = Model()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    assert runner.run(viewer, (source.evidence_id,)).acknowledged
    assert model.calls == 2  # Original author plus one necessary canonical correction.
    assert runner.run(viewer, (source.evidence_id,)).replayed and model.calls == 2
    with connection_factory() as c:
        states = c.execute(
            "SELECT statement FROM semantic_runs.object_local_state_entry_versions "
            "ORDER BY entry_version"
        ).fetchall()
        assert len(states) == 2 and "August 9" in states[-1][0]
