"""Ordinary source assimilation preserves participation before any personal view exists."""

import copy
import json

import pytest

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import RunId
from fyralis.objects import ObjectKind
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers import goal_participation_review as review
from fyralis.providers.codex_cli import CodexCliProtocolError
from fyralis.semantic_loop import RunCapability, reconciliation_request
from tests.retrieval.conftest import bind_objects, register_object
from tests.support.app_shared_identity_batch import CONFIG, staged

SOURCE = (
    "Project Lantern will deliver an integrated launch plan. "
    "Maya requested the plan from Owen and must approve its release scope. "
    "Owen owns implementation. Priya attended the discussion."
)


class CoreProvider(CodexCliProvider):
    def __init__(self, *, bad_quote=False, bad_scope_once=False):
        super().__init__(CodexCliConfig())
        self.generations = self.checks = self.corrections = 0
        self.bad_quote = bad_quote
        self.bad_scope_once = bad_scope_once

    def propose_atomic_joint_batch(self, request, sources, *args, **kwargs):
        self.generations += 1
        current = reconciliation_request(request, identity_pending=True)
        owner = next(
            o.object.token for o in current.object_catalog if o.canonical_name == "Project Lantern"
        )
        self.people = {
            o.canonical_name: o.object.token for o in current.object_catalog if o.kind == "person"
        }
        self.basis = current.trigger_evidence_handles[0].token
        return {
            "identity_batch": None,
            "response": {
                "kind": "finalize",
                "objects": [],
                "open_investigations": [],
                "investigation_decisions": [],
                "goal_updates": [
                    {
                        "operation": "add",
                        "goal": None,
                        "owner": owner,
                        "desired_state": "Deliver the integrated launch plan requested by Maya.",
                        "standing": "inferred",
                        "grounded_objects": [owner],
                        "contextual_objects": [],
                        "basis_evidence": [self.basis],
                        "inherit_prior_support": False,
                        "close_reason": None,
                        "reason": "The source establishes a continuing project outcome.",
                    }
                ],
            },
        }

    def _run_structured_stage(self, *, prompt, schema, stage_slug, **kwargs):
        if stage_slug == "core-goal-participation-review":
            self.checks += 1
            inputs = json.loads(prompt.splitlines()[-1])
            if self.bad_scope_once:
                assert schema["properties"]["reviewed_evidence"]["const"] == inputs[
                    "trigger_evidence"
                ]
                if self.checks == 2:
                    assert "reviewed_evidence must equal " + json.dumps(
                        inputs["trigger_evidence"]
                    ) in prompt
            row = inputs["proposal"]["response"]["goal_updates"][0]
            missing = not {self.people["Maya"], self.people["Owen"]} <= set(
                row["contextual_objects"]
            )
            result = {
                "complete": not missing,
                "reviewed_evidence": [self.basis],
                "gaps": [
                    {
                        "goal_index": 0,
                        "evidence": self.basis,
                        "quote": "Invented confirmation"
                        if self.bad_quote is True or (self.bad_quote == "once" and self.checks == 1)
                        else (
                            "Maya requested the plan from Owen and must approve its release scope."
                        ),
                        "reason": "Preserve Maya's request/approval and Owen's execution scope.",
                    }
                ]
                if missing
                else [],
            }
            if self.bad_scope_once and self.checks == 1:
                # Simulate a malformed provider response despite its constrained schema;
                # fallback feedback must let the same native workflow complete.
                result["reviewed_evidence"].append("h_supporting_original")
                return json.dumps(result).encode()
        elif stage_slug == "atomic-joint-proposal-review":
            self.corrections += 1
            assert "PROPOSAL_TARGET_REVIEW_JSON_BEGIN" in prompt, prompt
            payload = json.loads(
                prompt.split("PROPOSAL_TARGET_REVIEW_JSON_BEGIN\n")[1].split(
                    "\nPROPOSAL_TARGET_REVIEW_JSON_END"
                )[0]
            )
            assert payload["error"]["code"] == "core_goal_participation_gap"
            assert payload["affected_source_evidence"][0]["content"] == SOURCE
            assert len(payload["targets"]) == 1
            row = copy.deepcopy(payload["targets"][0]["current"])
            row["contextual_objects"] = [self.people["Maya"], self.people["Owen"]]
            row["reason"] = (
                "Maya requested the plan and approves release scope; Owen owns implementation."
            )
            result = {
                "full_repair_required": False,
                "edits": [{"path": "/response/goal_updates/0", "replacement": row}],
            }
        else:
            raise AssertionError(stage_slug)
        import jsonschema

        jsonschema.Draft202012Validator(schema).validate(result)
        return json.dumps(result).encode()


class CloseReportedGoal(CoreProvider):
    def propose_atomic_joint_batch(self, request, *args, **kwargs):
        from fyralis.providers.native_joint_wire import expand

        current = reconciliation_request(request, identity_pending=True)
        return expand({"identity_batch": None, "response": {
            "kind": "finalize", "objects": [], "open_investigations": [],
            "investigation_decisions": [], "goal_updates": [{
                "operation": "close", "goal": current.goals[0].handle.token,
                "standing": "inferred", "close_reason": "achieved",
                "basis_evidence": [current.trigger_evidence_handles[0].token],
                "reason": "This fixture source reports the scoped plan complete.",
            }],
        }})

    def review_core_goal_participation(self, inputs):
        return {"complete": True, "reviewed_evidence": inputs["trigger_evidence"], "gaps": []}


def setup(connection_factory, tenant, *, bad_quote=False, new_person=False, search=False):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}
                                     | ({RunCapability.SEARCH} if search else set())),
    )
    objects = {}
    for name, kind in (
        ("Project Lantern", ObjectKind.PROJECT),
        ("Maya", ObjectKind.PERSON),
        ("Owen", ObjectKind.PERSON),
        ("Priya", ObjectKind.PERSON),
    ):
        if new_person and name == "Maya":
            continue
        objects[name] = register_object(app.objects, tenant, name, name, kind=kind)
    bind_objects(
        app.objects, app.evidence.get(tenant, ids[0], viewer), (objects["Project Lantern"],), viewer
    )
    model = CoreProvider(bad_quote=bad_quote)
    return app, ids, viewer, objects, model


def test_invalid_review_can_correct_then_complete_the_original_core_workflow(
    connection_factory, tenant
):
    app, ids, viewer, _, model = setup(connection_factory, tenant, bad_quote="once")
    assert SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids).acknowledged
    assert (model.generations, model.checks, model.corrections) == (1, 3, 1)


def test_core_review_wrong_source_scope_corrects_and_publishes_then_replays(
    connection_factory, tenant
):
    app, ids, viewer, _, _ = setup(connection_factory, tenant)
    model = CoreProvider(bad_scope_once=True)
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    result = runner.run(viewer, ids)
    assert result.acknowledged and result.batch.terminal_outcome.goal_receipt
    assert (model.generations, model.checks, model.corrections) == (1, 3, 1)
    assert runner.run(viewer, ids).replayed
    assert (model.generations, model.checks, model.corrections) == (1, 3, 1)


@pytest.mark.parametrize("operation", ["add", "revise", "close", "reopen"])
def test_core_review_targets_each_supported_proposed_goal_operation(operation):
    inputs = {
        "trigger_evidence": ["E1"],
        "evidence": [{"handle": "E1", "content": "The scoped plan remains unapproved."}],
        "proposal": {"response": {"goal_updates": [{"operation": operation}]}},
    }
    result = review.feedback(inputs, {
        "complete": False, "reviewed_evidence": ["E1"],
        "gaps": [{"goal_index": 0, "evidence": "E1", "quote": "remains unapproved",
                  "reason": "Correct the proposed lifecycle or intent against this scope."}],
    })
    assert result["targets"] == [{"path": "/response/goal_updates/0", "kind": "goal_row"}]


def test_core_review_schema_binds_trigger_scope_without_excluding_support_quotations():
    import jsonschema

    inputs = {
        "trigger_evidence": ["E1", "E2"],
        "evidence": [{"handle": "S1", "content": "A supported earlier commitment."}],
        "proposal": {"response": {"goal_updates": [{"operation": "revise"}]}},
    }
    result = {"complete": False, "reviewed_evidence": ["E1", "E2"], "gaps": [{
        "goal_index": 0, "evidence": "S1", "quote": "earlier commitment",
        "reason": "Preserve the supported earlier commitment.",
    }]}
    schema = review.schema(inputs)
    jsonschema.Draft202012Validator(schema).validate(result)
    assert review.feedback(inputs, result)["targets"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.Draft202012Validator(schema).validate(
            result | {"reviewed_evidence": ["E1", "E2", "S1"]}
        )


@pytest.mark.parametrize("operation", ["close", "reopen"])
@pytest.mark.parametrize("interrupted", [False, True])
def test_lifecycle_review_withdraws_unsupported_change_preserving_state_and_recovery(
    connection_factory, tenant, operation, interrupted
):
    """Scripted source judgments traverse native review, full correction and publication."""
    from fyralis.providers.native_joint_wire import expand
    from tests.evidence.conftest import candidate

    app, ids, viewer, objects, baseline = setup(connection_factory, tenant)
    assert SharedIdentityBatchRunner(app, baseline, CONFIG).run(viewer, ids).acknowledged

    def append_source(key, text):
        source = candidate(tenant, "decisions", key, "1", order=2, content=text).model_copy(
            update={"attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)}
        )
        evidence = app.evidence.append_for_identity(source, "held:" + key).evidence
        bind_objects(app.objects, evidence, (objects["Project Lantern"],), viewer)
        return evidence.evidence_id

    if operation == "reopen":
        completed = append_source("completed-plan", "Project Lantern completed its launch plan.")

        assert SharedIdentityBatchRunner(app, CloseReportedGoal(), CONFIG).run(
            viewer, (completed,)
        ).acknowledged
    before = app.goals.load(
        tenant, viewer, app.retrieval.freeze_snapshot(tenant, viewer, RunId("before-lifecycle")),
        owner_object_ids=(objects["Project Lantern"].object_id,),
    ).goals[0]
    text = (
        "Project Lantern's launch plan remains unapproved. Maya still needs to review it."
        if operation == "close" else
        "Project Lantern's launch plan is reported complete. No renewed pursuit is proposed."
    )
    evidence_id = append_source("unsupported-lifecycle", text)

    class LifecycleReview(CodexCliProvider):
        generations = checks = corrections = 0

        def propose_atomic_joint_batch(self, request, sources, *args, **kwargs):
            self.generations += 1
            if self.generations == 2:
                assert kwargs["repair_feedback"]["code"] == "proposal_review_requires_full_repair"
                result = copy.deepcopy(kwargs["repair_feedback"]["rejected_proposal"])
                result["response"]["goal_updates"] = []
                return result
            current = reconciliation_request(request, identity_pending=True)
            goal = next(g for g in current.goals if g.desired_state == before.desired_state)
            basis = current.trigger_evidence_handles[0].token
            return expand({"identity_batch": None, "response": {
                "kind": "finalize", "open_investigations": [], "investigation_decisions": [],
                "objects": [{"object": goal.owner.token, "beliefs": [{
                    "decision": "current", "stable_question": "What is the launch plan status?",
                    "current_answer": text, "admission_path": "direct_durable",
                    "consequence": "Keeps the reported scope separate from lifecycle assumptions.",
                    "basis_evidence_handles": [basis], "contextual_objects": [],
                }], "remove": []}],
                "goal_updates": [{"operation": operation, "goal": goal.handle.token,
                    "standing": "inferred", "basis_evidence": [basis],
                    "close_reason": "achieved" if operation == "close" else None,
                    "reason": "This deliberately mistaken lifecycle proposal must be corrected.",
                }],
            }})

        def _run_structured_stage(self, *, prompt, schema, stage_slug, **kwargs):
            import jsonschema

            if stage_slug == "core-goal-participation-review":
                self.checks += 1
                inputs = json.loads(prompt.splitlines()[-1])
                wrong = bool(inputs["proposal"]["response"]["goal_updates"])
                result = {"complete": not wrong,
                          "reviewed_evidence": inputs["trigger_evidence"], "gaps": [{
                    "goal_index": 0, "evidence": inputs["trigger_evidence"][0],
                    "quote": text, "reason": "Withdraw the unsupported lifecycle change.",
                }] if wrong else []}
            elif stage_slug == "atomic-joint-proposal-review":
                self.corrections += 1
                payload = json.loads(prompt.split("PROPOSAL_TARGET_REVIEW_JSON_BEGIN\n")[1].split(
                    "\nPROPOSAL_TARGET_REVIEW_JSON_END"
                )[0])
                assert payload["targets"][0]["kind"] == "goal_row"
                assert payload["targets"][0]["current"]["operation"] == operation
                result = {"full_repair_required": True, "edits": []}
            else:
                raise AssertionError(stage_slug)
            jsonschema.Draft202012Validator(schema).validate(result)
            return json.dumps(result).encode()

    model = LifecycleReview(CodexCliConfig())

    def fault(stage):
        if stage == "after_core_participation_review":
            raise RuntimeError("interrupt after corrected lifecycle review")

    if interrupted:
        with pytest.raises(RuntimeError, match="corrected lifecycle review"):
            SharedIdentityBatchRunner(app, model, CONFIG, fault=fault).run(viewer, (evidence_id,))
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    result = runner.run(viewer, (evidence_id,))
    assert result.acknowledged
    snapshot = app.retrieval.freeze_snapshot(tenant, viewer, RunId("after-lifecycle"))
    after = app.goals.load(tenant, viewer, snapshot,
                          owner_object_ids=(objects["Project Lantern"].object_id,)).goals[0]
    assert after == before
    state = app.object_states.load(tenant, viewer, snapshot, (objects["Project Lantern"].object_id,))
    assert [entry.statement for entry in state.targets[0].current.active_entries] == [text]
    assert (model.generations, model.checks, model.corrections) == (2, 2, 1)
    assert runner.run(viewer, (evidence_id,)).replayed
    assert (model.generations, model.checks, model.corrections) == (2, 2, 1)


@pytest.mark.parametrize("interrupted", [False, True])
@pytest.mark.parametrize("private", [False, True])
@pytest.mark.parametrize("correction", [False, True])
@pytest.mark.parametrize("prior_owner_only", [False, True])
def test_closed_goal_participant_omission_corrects_publishes_reads_and_replays(
    connection_factory, tenant, interrupted, private, correction, prior_owner_only
):
    _participant_correction_workflow(
        connection_factory, tenant, interrupted, private, correction, prior_owner_only, closed=True
    )


@pytest.mark.parametrize("interrupted", [False, True])
@pytest.mark.parametrize("private", [False, True])
def test_active_goal_complete_basis_correction_publishes_reads_and_replays(
    connection_factory, tenant, interrupted, private
):
    _participant_correction_workflow(
        connection_factory, tenant, interrupted, private, correction=True,
        prior_owner_only=True, closed=False,
    )


def _participant_correction_workflow(
    connection_factory, tenant, interrupted, private, correction, prior_owner_only, *, closed
):
    from fyralis.providers.native_joint_wire import expand
    from tests.evidence.conftest import candidate

    app, ids, public, objects, baseline = setup(connection_factory, tenant, search=correction)
    if prior_owner_only:
        company = register_object(app.objects, tenant, "Rook", "prior-company", kind=ObjectKind.ORGANIZATION)
    if correction or prior_owner_only:
        class MistakenInitialParticipant(CoreProvider):
            def propose_atomic_joint_batch(self, *args, **kwargs):
                proposal = super().propose_atomic_joint_batch(*args, **kwargs)
                row = proposal["response"]["goal_updates"][0]
                if prior_owner_only:
                    request = reconciliation_request(args[0], identity_pending=True)
                    row["owner"] = next(o.object.token for o in request.object_catalog
                                        if o.canonical_name == "Rook")
                # Deliberately inject an earlier attribution error. Its immutable
                # publication must survive correction of the current Goal.
                if correction:
                    row["grounded_objects"].append(self.people["Priya"])
                return proposal

        baseline = MistakenInitialParticipant()
    baseline_config = CONFIG.model_copy(update={"company_state_owner_object_id": company.object_id}
                                         ) if prior_owner_only else CONFIG
    assert SharedIdentityBatchRunner(app, baseline, baseline_config).run(public, ids).acknowledged

    def append_source(key, text, viewer, protected=False):
        source = candidate(tenant, "decisions", key, "1", order=2, content=text).model_copy(
            update={"attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)}
        )
        if protected:
            source = source.model_copy(update={"access": source.access.model_copy(
                update={"required_compartments": frozenset({"private"})}
            )})
        evidence = app.evidence.append_for_identity(source, "held:" + key).evidence
        bind_objects(app.objects, evidence, (objects["Project Lantern"],), viewer)
        return evidence.evidence_id

    if closed:
        completed = append_source("closed-plan", "Project Lantern completed its launch plan.", public)
        assert SharedIdentityBatchRunner(app, CloseReportedGoal(), baseline_config).run(
            public, (completed,)
        ).acknowledged
    snapshot = app.retrieval.freeze_snapshot(tenant, public, RunId("before-closed-participant"))
    previous = app.goals.load(tenant, public, snapshot,
                             object_ids=(objects["Project Lantern"].object_id,)).goals[0]
    assert previous.status == ("closed" if closed else "active")
    viewer = public.model_copy(update={"compartments": frozenset({"private"})}) if private else public
    text = (
        "Maya requested and approved Project Lantern's launch plan; Owen implemented it. "
        "Priya only attended the discussion and did not request, implement or approve the plan."
        if correction else
        "Priya reviewed Project Lantern's completed launch plan and approved its release scope."
    )
    if prior_owner_only:
        text = "Rook: " + text
    evidence_id = append_source("closed-participant", text, viewer, private)

    class ClosedParticipant(CodexCliProvider):
        generations = checks = corrections = 0

        def propose_atomic_joint_batch(
            self, request, sources, execute_search, lookup_batch, current_turn, **kwargs
        ):
            self.generations += 1
            current = reconciliation_request(request, identity_pending=True)
            if prior_owner_only:
                from fyralis.providers import IdentityBatchLookup
                from fyralis.semantic_loop import GoalLookupCall

                lookup_batch(IdentityBatchLookup.model_validate_json(json.dumps({
                    "sources": [{"source": "S1", "names": ["Rook"]}],
                })))
                current = reconciliation_request(current_turn(), identity_pending=True)
                owner = next(o.object for o in current.object_catalog if o.canonical_name == "Rook")
                kwargs["lookup_goals"](GoalLookupCall(owner=owner).model_dump(mode="json"))
                current = reconciliation_request(current_turn(), identity_pending=True)
            goal = next(g for g in current.goals if g.desired_state == previous.desired_state)
            self.person = next(o.object.token for o in current.object_catalog
                               if o.canonical_name == "Priya")
            self.supported_people = [o.object.token for o in current.object_catalog
                                     if o.canonical_name in {"Maya", "Owen"}]
            self.prior_basis = [h.token for h in goal.basis_evidence]
            if correction:
                from fyralis.semantic_loop import InlineSearchQuestions

                assert len(self.prior_basis) == len(previous.supporting_evidence_ids)
                # Read the issued predecessor originals through the actual native
                # boundary before proposing to replace a historical attribution.
                delivered = {e.handle.token for e in current.evidence}
                unread = tuple(h for h in self.prior_basis if h not in delivered)
                if unread:
                    execute_search(InlineSearchQuestions(
                        questions=tuple("evidence:" + h for h in unread)
                    ))
                refreshed = reconciliation_request(current_turn(), identity_pending=True)
                assert set(self.prior_basis) <= {e.handle.token for e in refreshed.evidence}
                if prior_owner_only:
                    assert goal.owner not in {
                        h for e in refreshed.evidence for h in e.bound_object_handles
                    }
            self.basis = current.trigger_evidence_handles[0].token
            self.revision = {
                "operation": "revise", "goal": goal.handle.token, "owner": None,
                "desired_state": goal.desired_state, "standing": "inferred",
                "grounded_objects": [h.token for h in goal.grounded_objects
                                     if h.token != self.person],
                "contextual_objects": self.supported_people if correction else [self.person],
                "basis_evidence": [self.basis], "inherit_prior_support": False,
                "close_reason": None,
                "reason": "Retain the precise roles established by the source.",
            }
            if not closed and kwargs.get("repair_feedback") is not None:
                feedback = kwargs["repair_feedback"]
                assert feedback["code"] == "canonical_admission_rejected"
                assert list(feedback["errors"]) == ["goal_object_not_grounded"]
                assert feedback["rejected_proposal"]["response"]["goal_updates"]
                self.corrections += 1
                self.revision["basis_evidence"] = [*self.prior_basis, self.basis]
            return expand({"identity_batch": None, "response": {
                "kind": "finalize", "goal_updates": [] if closed else [self.revision],
                "open_investigations": [],
                "investigation_decisions": [], "objects": [{"object": goal.owner.token,
                    "beliefs": [{"decision": "current", "stable_question": "Who reviewed the plan?",
                        "current_answer": text, "basis_evidence_handles": [self.basis],
                        "admission_path": "direct_durable", "contextual_objects": [self.person],
                        "consequence": "Retains the source's precise participant roles in completed work.",
                    }], "remove": []}],
            }})

        def _run_structured_stage(self, *, prompt, schema, stage_slug, **kwargs):
            import jsonschema

            if stage_slug == "core-goal-participation-review":
                self.checks += 1
                inputs = json.loads(prompt.splitlines()[-1])
                missing = not inputs["proposal"]["response"]["goal_updates"]
                result = {"complete": not missing, "reviewed_evidence": inputs["trigger_evidence"],
                    "gaps": [{"goal_index": 0, "evidence": self.basis, "quote": text,
                              "reason": "Correct the participants while keeping the Goal closed."}]
                    if missing else []}
            elif stage_slug == "atomic-joint-proposal-review":
                self.corrections += 1
                payload = json.loads(prompt.split("PROPOSAL_TARGET_REVIEW_JSON_BEGIN\n")[1].split(
                    "\nPROPOSAL_TARGET_REVIEW_JSON_END"
                )[0])
                if closed and self.corrections == 1:
                    assert payload["targets"][0]["kind"] == "goal_append"
                    row = copy.deepcopy(self.revision)
                else:
                    assert payload["targets"][0]["kind"] == "goal_row"
                    assert payload["error"]["errors"] == [
                        "goal_closed_revision_requires_prior_support" if closed
                        else "goal_object_not_grounded"
                    ]
                    row = copy.deepcopy(payload["targets"][0]["current"])
                    if correction:
                        row["basis_evidence"] = [*self.prior_basis, self.basis]
                    else:
                        row["inherit_prior_support"] = True
                result = {"full_repair_required": False,
                          "edits": [{"path": "/response/goal_updates/0", "replacement": row}]}
            else:
                raise AssertionError(stage_slug)
            jsonschema.Draft202012Validator(schema).validate(result)
            return json.dumps(result).encode()

    model = ClosedParticipant(CodexCliConfig())
    config = CONFIG.model_copy(update={"max_search_rounds": 1}) if correction else CONFIG

    def fault(stage):
        if stage == "after_core_participation_review":
            raise RuntimeError("interrupt after closed-participant approval")

    if interrupted:
        with pytest.raises(RuntimeError, match="closed-participant approval"):
            SharedIdentityBatchRunner(app, model, config, fault=fault).run(viewer, (evidence_id,))
    runner = SharedIdentityBatchRunner(app, model, config)
    result = runner.run(viewer, (evidence_id,))
    assert result.acknowledged
    current_snapshot = app.retrieval.freeze_snapshot(tenant, viewer, RunId("closed-participant-read"))
    goal = app.goals.load(tenant, viewer, current_snapshot,
                         goal_ids=(previous.goal_id,)).goals[0]
    assert (goal.goal_id, goal.desired_state, goal.owner_object_id, goal.standing,
            goal.status, goal.close_reason) == (
        previous.goal_id, previous.desired_state, previous.owner_object_id, previous.standing,
        previous.status, previous.close_reason)
    expected_people = ("Maya", "Owen") if correction else ("Maya", "Owen", "Priya")
    assert set(goal.contextual_object_ids) == {objects[n].object_id for n in expected_people}
    person_goals = app.goals.load(tenant, viewer, current_snapshot,
                                 object_ids=(objects["Priya"].object_id,)).goals
    if correction:
        assert objects["Priya"].object_id in previous.grounded_object_ids
        assert objects["Priya"].object_id not in goal.grounded_object_ids
        assert person_goals == ()
    else:
        assert person_goals == (goal,)
    assert set(goal.supporting_evidence_ids) == {*previous.supporting_evidence_ids, evidence_id}
    history = app.goals.history(tenant, viewer, current_snapshot, goal_id=goal.goal_id,
                               publication_sequence=goal.publication_sequence)
    assert history[1] == previous and goal.version == previous.version + 1
    assert runner.run(viewer, (evidence_id,)).replayed
    assert (model.generations, model.checks, model.corrections) == (
        (1, 3, 2) if closed else (2, 2, 1)
    )
    if private:
        public_snapshot = app.retrieval.freeze_snapshot(tenant, public, RunId("private-head-read"))
        assert not app.goals.load(tenant, public, public_snapshot, goal_ids=(goal.goal_id,)).goals


def test_completed_work_goal_can_be_withdrawn_preserving_state_and_valid_goal_on_recovery(
    connection_factory, tenant
):
    """Scripted judgments over original Done text; exercise the actual core repair boundary."""
    from fyralis.providers.native_joint_wire import expand
    from tests.support.goal_selection import CORPUS, cases

    case = next(c for c in cases() if c["name"] == "scoped_done_work")
    originals = {s["evidence_id"]: s for s in json.loads(CORPUS.read_text())["sources"]}
    contents = (SOURCE, *(originals[e]["content"] for e in case["evidence_ids"]))
    # Synthetic ownership and source registration isolate publication mechanics. This
    # is not a reconstruction of Alpen's company/authority context or a live judgment.
    app, ids, viewer = staged(
        connection_factory, tenant, contents,
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    project = register_object(
        app.objects, tenant, "Project Lantern", "Project Lantern", kind=ObjectKind.PROJECT
    )
    alpen = register_object(app.objects, tenant, "Alpen", "Alpen", kind=ObjectKind.PROJECT)
    for name in ("Maya", "Owen"):
        register_object(app.objects, tenant, name, name, kind=ObjectKind.PERSON)
    for identifier in ids:
        target = project if identifier == ids[0] else alpen
        bind_objects(app.objects, app.evidence.get(tenant, identifier, viewer), (target,), viewer)
    progress = (
        "STR-3768 reports its right-sizing scope Done. The earlier staging-only three-host "
        "option remains a separate pending decision; preserve quorum and apply sequencing."
    )

    class CompletedWork(CoreProvider):
        def propose_atomic_joint_batch(self, request, sources, *args, **kwargs):
            proposal = super().propose_atomic_joint_batch(request, sources, *args, **kwargs)
            current = reconciliation_request(request, identity_pending=True)
            self.triggers = [h.token for h in current.trigger_evidence_handles]
            by_content = {e.content: e.handle.token for e in current.evidence}
            self.done_basis = by_content[contents[1]]
            work_owner = next(
                o.object.token for o in current.object_catalog if o.canonical_name == "Alpen"
            )
            row = proposal["response"]["goal_updates"][0]
            row["basis_evidence"] = [by_content[SOURCE]]
            row["contextual_objects"] = [self.people["Maya"], self.people["Owen"]]
            proposal["response"]["objects"] = expand({
                "identity_batch": None,
                "response": {"kind": "finalize", "objects": [{
                    "object": work_owner,
                    "beliefs": [{
                        "decision": "current",
                        "stable_question": "What is STR-3768's scope and status?",
                        "current_answer": progress, "admission_path": "direct_durable",
                        "consequence": "Retains completed progress and the pending option.",
                        "basis_evidence_handles": [by_content[c] for c in contents[1:]],
                        "contextual_objects": [],
                    }], "remove": [],
                }], "goal_updates": [], "open_investigations": [], "investigation_decisions": []},
            })["response"]["objects"]
            if self.generations == 1:
                self.valid = copy.deepcopy(proposal)
                proposal["response"]["goal_updates"].append(row | {
                    "owner": work_owner, "grounded_objects": [work_owner],
                    "desired_state": "Complete STR-3768 right-sizing and prove acceptance.",
                    "contextual_objects": [], "basis_evidence": [self.done_basis],
                    "reason": "Deployment and cost logs are absent, so the scope is active.",
                })
            else:
                assert kwargs["repair_feedback"]["code"] == "proposal_review_requires_full_repair"
                assert kwargs["repair_feedback"]["gaps"][0]["quote"] == "Jira status: Done"
                assert proposal == self.valid  # Preserve every supported sibling byte.
            return proposal

        def _run_structured_stage(self, *, prompt, schema, stage_slug, **kwargs):
            if stage_slug == "core-goal-participation-review":
                self.checks += 1
                inputs = json.loads(prompt.splitlines()[-1])
                unsupported = len(inputs["proposal"]["response"]["goal_updates"]) == 2
                result = {
                    "complete": not unsupported, "reviewed_evidence": self.triggers,
                    "gaps": [{
                        "goal_index": 1, "evidence": self.done_basis, "quote": "Jira status: Done",
                        "reason": "Withdraw this active Goal; missing logs do not establish intent.",
                    }] if unsupported else [],
                }
            elif stage_slug == "atomic-joint-proposal-review":
                self.corrections += 1
                payload = json.loads(prompt.split("PROPOSAL_TARGET_REVIEW_JSON_BEGIN\n")[1].split(
                    "\nPROPOSAL_TARGET_REVIEW_JSON_END"
                )[0])
                assert payload["targets"][0]["path"] == "/response/goal_updates/1"
                assert payload["affected_source_evidence"][0]["content"] == contents[1]
                result = {"full_repair_required": True, "edits": []}
            else:
                raise AssertionError(stage_slug)
            import jsonschema

            jsonschema.Draft202012Validator(schema).validate(result)
            return json.dumps(result).encode()

    model = CompletedWork()

    def fault(stage):
        if stage == "after_core_participation_review":
            raise RuntimeError("Interrupted after corrected selection approval")

    with pytest.raises(RuntimeError, match="corrected selection approval"):
        SharedIdentityBatchRunner(app, model, CONFIG, fault=fault).run(viewer, ids)
    assert (model.generations, model.checks, model.corrections) == (2, 2, 1)
    with connection_factory() as connection:
        count = connection.execute("SELECT count(*) FROM semantic_runs.goal_versions").fetchone()[0]
        assert count == 0
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    assert runner.run(viewer, ids).acknowledged
    snapshot = app.retrieval.freeze_snapshot(tenant, viewer, RunId("corrected-goal-read"))
    goals = app.goals.load(tenant, viewer, snapshot, object_ids=(project.object_id,)).goals
    assert len(goals) == 1
    assert goals[0].desired_state == model.valid["response"]["goal_updates"][0]["desired_state"]
    assert goals[0].standing == "inferred"
    assert set(goals[0].supporting_evidence_ids) == {ids[0]}
    assert not app.goals.load(tenant, viewer, snapshot, object_ids=(alpen.object_id,)).goals
    states = app.object_states.load(tenant, viewer, snapshot, (alpen.object_id,))
    entries = states.targets[0].current.active_entries
    assert len(entries) == 1
    assert entries[0].statement == progress
    assert set(entries[0].basis_evidence_ids) == set(ids[1:])
    assert runner.run(viewer, ids).replayed
    assert (model.generations, model.checks, model.corrections) == (2, 2, 1)


def test_approved_core_draft_recovers_without_repeating_generation_or_review(
    connection_factory, tenant
):
    app, ids, viewer, _, model = setup(connection_factory, tenant)

    def fault(stage):
        if stage == "after_core_participation_review":
            raise RuntimeError("Interrupted after approved core review")

    with pytest.raises(RuntimeError, match="approved core review"):
        SharedIdentityBatchRunner(app, model, CONFIG, fault=fault).run(viewer, ids)
    assert (model.generations, model.checks, model.corrections) == (1, 2, 1)
    assert SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids).acknowledged
    assert (model.generations, model.checks, model.corrections) == (1, 2, 1)


def test_same_submission_person_creation_is_preserved_in_core_goal_context(
    connection_factory, tenant
):
    app, ids, viewer, _, _ = setup(connection_factory, tenant, new_person=True)

    class NewPerson(CoreProvider):
        def propose_atomic_joint_batch(self, request, sources, *args, **kwargs):
            proposal = super().propose_atomic_joint_batch(request, sources, *args, **kwargs)
            self.people["Maya"] = "S1/N1"
            proposal["identity_batch"] = {
                "sources": [
                    {
                        "source": "S1",
                        "decisions": {
                            "proposals": [
                                {
                                    "action": "create",
                                    "mention": {
                                        "text": "Maya",
                                        "passage": sources[0]["passages"][0]["handle"],
                                        "quote": None,
                                        "occurrence": None,
                                    },
                                    "targets": [],
                                    "local_id": "N1",
                                    "name": "Maya",
                                    "kind": "person",
                                    "support": [],
                                    "reason": "Material requesting participant.",
                                    "author_fallback": False,
                                }
                            ]
                        },
                    }
                ],
                "finish": True,
            }
            return proposal

    model = NewPerson()
    assert SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids).acknowledged
    with connection_factory() as c:
        row = c.execute(
            "SELECT record FROM semantic_runs.goal_versions WHERE tenant_id=%s", (str(tenant),)
        ).fetchone()[0]
    assert len(row["contextual_object_ids"]) == 2
    assert all(identifier.startswith("obj_") for identifier in row["contextual_object_ids"])
    assert (model.generations, model.checks, model.corrections) == (1, 2, 1)


def test_missing_goal_row_is_added_through_the_same_native_core_boundary(
    connection_factory, tenant
):
    app, ids, viewer, _, _ = setup(connection_factory, tenant)

    class OmittedGoal(CoreProvider):
        def propose_atomic_joint_batch(self, request, sources, *args, **kwargs):
            proposal = super().propose_atomic_joint_batch(request, sources, *args, **kwargs)
            self.row = proposal["response"]["goal_updates"].pop()
            return proposal

        def _run_structured_stage(self, *, prompt, schema, stage_slug, **kwargs):
            if stage_slug == "core-goal-participation-review":
                inputs = json.loads(prompt.splitlines()[-1])
                if not inputs["proposal"]["response"]["goal_updates"]:
                    inputs["proposal"]["response"]["goal_updates"] = [self.row]
                    prompt = prompt.rsplit("\n", 1)[0] + "\n" + json.dumps(inputs)
            elif stage_slug == "atomic-joint-proposal-review":
                payload = json.loads(
                    prompt.split("PROPOSAL_TARGET_REVIEW_JSON_BEGIN\n")[1].split(
                        "\nPROPOSAL_TARGET_REVIEW_JSON_END"
                    )[0]
                )
                assert payload["targets"][0]["kind"] == "goal_append"
                payload["targets"][0]["current"] = self.row
                prompt = (
                    prompt.split("PROPOSAL_TARGET_REVIEW_JSON_BEGIN\n")[0]
                    + "PROPOSAL_TARGET_REVIEW_JSON_BEGIN\n"
                    + json.dumps(payload)
                    + "\nPROPOSAL_TARGET_REVIEW_JSON_END"
                )
            return super()._run_structured_stage(
                prompt=prompt, schema=schema, stage_slug=stage_slug, **kwargs
            )

    model = OmittedGoal()
    assert SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids).acknowledged
    assert (model.generations, model.checks, model.corrections) == (1, 2, 1)


def test_participation_correction_preserves_pursuing_owner_and_standing():
    from fyralis.providers.native_joint_repair import apply_targets

    row = {
        "operation": "add",
        "goal": None,
        "owner": "company",
        "standing": "inferred",
        "desired_state": "Launch",
        "basis_evidence": ["E1"],
        "contextual_objects": [],
    }
    previous = {"response": {"goal_updates": [row]}}
    feedback = {
        "code": "core_goal_participation_gap",
        "targets": [{"path": "/response/goal_updates/0", "kind": "goal_row"}],
    }
    changed = row | {"owner": "person", "contextual_objects": ["person"]}
    with pytest.raises(ValueError, match="ownership"):
        apply_targets(
            previous,
            {
                "full_repair_required": False,
                "edits": [{"path": "/response/goal_updates/0", "replacement": changed}],
            },
            feedback=feedback,
            readable_evidence={"E1"},
        )


def test_normal_core_omission_corrects_publishes_person_lookup_and_replays(
    connection_factory, tenant
):
    app, ids, viewer, objects, model = setup(connection_factory, tenant)
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    result = runner.run(viewer, ids)
    assert result.acknowledged
    assert (model.generations, model.checks, model.corrections) == (1, 2, 1)
    snapshot = app.retrieval.freeze_snapshot(tenant, viewer, RunId("person-read"))
    goal = app.goals.load(tenant, viewer, snapshot, object_ids=(objects["Maya"].object_id,)).goals[
        0
    ]
    assert goal.owner_object_id == objects["Project Lantern"].object_id
    assert set(goal.contextual_object_ids) == {objects["Maya"].object_id, objects["Owen"].object_id}
    assert objects["Priya"].object_id not in goal.contextual_object_ids
    assert goal.standing == "inferred"
    assert "Maya requested the plan and approves release scope" in goal.reason
    assert runner.run(viewer, ids).replayed
    assert (model.generations, model.checks, model.corrections) == (1, 2, 1)
    with connection_factory() as c:
        assert (
            c.execute(
                "SELECT count(*) FROM semantic_runs.person_goal_views WHERE tenant_id=%s",
                (str(tenant),),
            ).fetchone()[0]
            == 0
        )


def test_participation_only_revision_reuses_the_pursuit_and_survives_replay(
    connection_factory, tenant
):
    from tests.evidence.conftest import candidate
    from tests.retrieval.conftest import bind_objects

    app, ids, viewer, objects, historical = setup(connection_factory, tenant)
    historical.review_core_goal_participation = lambda inputs: {
        "complete": True, "reviewed_evidence": inputs["trigger_evidence"], "gaps": []
    }
    assert SharedIdentityBatchRunner(app, historical, CONFIG).run(viewer, ids).acknowledged
    snapshot = app.retrieval.freeze_snapshot(tenant, viewer, RunId("before-participant"))
    previous = app.goals.load(tenant, viewer, snapshot,
                             owner_object_ids=(objects["Project Lantern"].object_id,)).goals[0]
    source = candidate(tenant, "decisions", "participant-followup", "1", order=2,
                       content=SOURCE)
    source = source.model_copy(update={"attributes": (
        ("native_signal_type", "architecture_decisions.adr.decision"),
    )})
    evidence = app.evidence.append_for_identity(source, "held:participant-followup").evidence
    bind_objects(app.objects, evidence, (objects["Project Lantern"],), viewer)

    class ReviseParticipant(CoreProvider):
        def propose_atomic_joint_batch(self, request, sources, *args, **kwargs):
            proposal = super().propose_atomic_joint_batch(request, sources, *args, **kwargs)
            current = reconciliation_request(request, identity_pending=True)
            existing = next(g for g in current.goals if g.desired_state == previous.desired_state)
            row = proposal["response"]["goal_updates"][0]
            row.update(operation="revise", goal=existing.handle.token, owner=None,
                       desired_state=previous.desired_state, inherit_prior_support=True)
            return proposal

    model = ReviseParticipant()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    result = runner.run(viewer, (evidence.evidence_id,))
    assert result.acknowledged
    after = app.retrieval.freeze_snapshot(tenant, viewer, RunId("after-participant"))
    current = app.goals.load(tenant, viewer, after,
                            object_ids=(objects["Maya"].object_id,)).goals[0]
    assert (current.goal_id, current.owner_object_id, current.desired_state, current.standing) == (
        previous.goal_id, previous.owner_object_id, previous.desired_state, previous.standing
    )
    assert current.version == previous.version + 1
    assert set(current.contextual_object_ids) == {objects["Maya"].object_id, objects["Owen"].object_id}
    assert set(previous.supporting_evidence_ids) <= set(current.supporting_evidence_ids)
    assert runner.run(viewer, (evidence.evidence_id,)).replayed
    assert (model.generations, model.checks, model.corrections) == (1, 2, 1)


def test_invalid_review_quote_cannot_publish_company_goals(connection_factory, tenant):
    app, ids, viewer, _, model = setup(connection_factory, tenant, bad_quote=True)
    with pytest.raises(CodexCliProtocolError, match="original Evidence"):
        SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids)
    with connection_factory() as c:
        assert (
            c.execute(
                "SELECT count(*) FROM semantic_runs.goal_versions WHERE tenant_id=%s",
                (str(tenant),),
            ).fetchone()[0]
            == 0
        )
    assert model.corrections == 0


def test_core_review_requires_trigger_accounting_and_rejects_stale_scope():
    inputs = {
        "trigger_evidence": ["E1", "E2"],
        "evidence": [{"handle": "E1", "content": SOURCE}],
        "proposal": {"response": {"goal_updates": []}},
    }
    with pytest.raises(ValueError, match="every trigger"):
        review.feedback(inputs, {"complete": True, "reviewed_evidence": ["E1"], "gaps": []})
    with pytest.raises(ValueError, match="disagree"):
        review.feedback(inputs, {"complete": False, "reviewed_evidence": ["E1", "E2"], "gaps": []})


def test_stale_approved_review_is_rechecked_after_durable_proposal_change(
    connection_factory, tenant
):
    from psycopg.types.json import Jsonb

    app, ids, viewer, _, model = setup(connection_factory, tenant)

    def fault(stage):
        if stage == "after_core_participation_review":
            raise RuntimeError("Interrupted after approval")

    with pytest.raises(RuntimeError, match="approval"):
        SharedIdentityBatchRunner(app, model, CONFIG, fault=fault).run(viewer, ids)
    with connection_factory() as c:
        batch_id, recovery = c.execute(
            "SELECT batch_id,recovery_json FROM workflow_assimilation.shared_identity_sessions "
            "WHERE tenant_id=%s",
            (str(tenant),),
        ).fetchone()
        recovery["state_draft"]["proposal"]["response"]["goal_updates"][0][
            "contextual_objects"
        ] = []
        c.execute(
            "UPDATE workflow_assimilation.shared_identity_sessions SET recovery_json=%s "
            "WHERE tenant_id=%s AND batch_id=%s",
            (Jsonb(recovery), str(tenant), batch_id),
        )
    assert SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids).acknowledged
    assert (model.generations, model.checks, model.corrections) == (1, 4, 2)


def test_missing_required_core_reviewer_fails_preflight_before_generation(
    connection_factory, tenant
):
    from fyralis.semantic_loop import SemanticModelPreflightError

    app, ids, viewer, _, model = setup(connection_factory, tenant)
    model.review_core_goal_participation = None
    with pytest.raises(
        SemanticModelPreflightError, match="core_goal_participation_review_unavailable"
    ):
        SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids)
    assert model.generations == model.checks == model.corrections == 0


def test_core_source_relationship_reaches_composed_worker_and_protected_personal_view(
    connection_factory, tenant
):
    from pydantic import SecretStr

    from fyralis.app import GoalHostPolicy, compose_runtime
    from fyralis.product import ProductGoalBrowserHttpApp
    from fyralis.providers import ScriptedProvider
    from tests.goals.test_person_goal_core import card
    from tests.product.test_browser_session import invoke

    app, ids, viewer, objects, core_model = setup(connection_factory, tenant)
    assert SharedIdentityBatchRunner(app, core_model, CONFIG).run(viewer, ids).acknowledged
    person = objects["Maya"].object_id
    owner = objects["Project Lantern"].object_id

    class Presentation:
        calls = 0

        def prepare_person_goals(self, session):
            self.calls += 1
            goal = session.packet()["direct_person_goals"][0]
            session.goal(goal)
            source = next(s for s in session.packet()["sources"] if "Maya requested" in s["text"])
            value = card() | {
                "goal": goal,
                "relationship": "You requested the plan and review scope.",
            }
            for field in (
                "relationship_support",
                "priority_support",
                "status_support",
                "next_support",
            ):
                value[field] = [
                    {
                        "source": source["handle"],
                        "quote": ("Maya requested the plan from Owen "
                                  "and must approve its release scope."),
                    }
                ]
            assert session.submit(
                {
                    "cards": [value],
                    "dispositions": [],
                    "coverage": "One core-linked Goal; completion remains unknown.",
                }
            )["acknowledged"]
            session.check_coverage({"complete": True, "missing_or_incorrect": []})
            return session.released_result().model_dump(mode="json")

    presentation = Presentation()
    composed = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        person_goal_model=presentation,
        person_goal_actor_object_id=person,
        person_goal_owner_object_ids=frozenset({owner}),
        person_goal_authorizer=lambda p, o: p == viewer and o == person,
        goal_gap_reader_authorizer=lambda p, g: p == viewer and g.owner_object_id == owner,
        goal_gap_worker_authorizer=lambda p: p == viewer,
    )
    assert composed.goal_gap_worker.run_once(viewer).person_goal_review["status"] == "completed"
    before = (core_model.generations, core_model.checks, core_model.corrections, presentation.calls)
    policy = GoalHostPolicy(
        principal=viewer, actor_object_id=person, product_goal_owner_object_ids=frozenset({owner})
    )
    secret = "core-participation-product-secret-0123456789"
    product = ProductGoalBrowserHttpApp(
        composed, bearer_secret=SecretStr(secret), policy=policy, origin="https://fyralis.example"
    )
    assert invoke(product, "GET", "/company/personal-goals")[0] == 401
    login = invoke(
        product,
        "POST",
        "/session",
        ((b"origin", b"https://fyralis.example"), (b"authorization", f"Bearer {secret}".encode())),
    )
    cookie = login[1]["set-cookie"].split(";", 1)[0].encode()
    status, _, body = invoke(product, "GET", "/company/personal-goals", ((b"cookie", cookie),))
    assert status == 200
    assert body["view"]["cards"][0]["person_id"] == person
    assert body["view"]["cards"][0]["status"] == "unknown"
    assert body["view"]["cards"][0]["next_move"]
    assert body["core"]["items"][0]["goal"]["contextual_object_ids"]
    assert body["core"]["items"][0]["gap"]["freshness"] == "unassessed"
    assert composed.goal_gap_worker.run_once(viewer).person_goal_review["status"] == "idle"
    assert (
        core_model.generations,
        core_model.checks,
        core_model.corrections,
        presentation.calls,
    ) == before
    with connection_factory() as c:
        assert (
            c.execute(
                "SELECT count(*) FROM semantic_runs.goal_versions WHERE tenant_id=%s",
                (str(tenant),),
            ).fetchone()[0]
            == 1
        )
