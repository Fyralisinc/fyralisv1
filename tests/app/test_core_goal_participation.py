"""Author-supplied Goal relationships retain canonical lifecycle, source rights and history.

Historical codec tests do not dispatch the retired reviewer or promise semantic completeness.
"""

import json

import pytest

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import RunId
from fyralis.objects import ObjectKind
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers import goal_participation_review as review
from fyralis.semantic_loop import RunCapability, reconciliation_request
from tests.retrieval.conftest import bind_objects, register_object
from tests.support.app_shared_identity_batch import CONFIG, staged

SOURCE = (
    "Project Lantern will deliver an integrated launch plan. "
    "Maya requested the plan from Owen and must approve its release scope. "
    "Owen owns implementation. Priya attended the discussion."
)


class CoreProvider(CodexCliProvider):
    supports_atomic_joint_staging = False  # Author-supplied terminal fixture.

    def __init__(self):
        super().__init__(CodexCliConfig())
        self.generations = self.checks = self.corrections = 0

    def review_core_goal_participation(self, *args, **kwargs):
        raise AssertionError("retired independent reviewer was invoked")

    def _run_structured_stage(self, **kwargs):
        raise AssertionError("author-supplied fixture must not dispatch another model")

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
                        "contextual_objects": [
                            self.people.get("Maya", "S1/N1"),
                            self.people["Owen"],
                        ],
                        "basis_evidence": [self.basis],
                        "inherit_prior_support": False,
                        "close_reason": None,
                        "reason": "Maya requested the plan and approves release scope; "
                        "Owen owns implementation.",
                    }
                ],
            },
        }


class CloseReportedGoal(CoreProvider):
    def propose_atomic_joint_batch(self, request, *args, **kwargs):
        from fyralis.providers.native_joint_wire import expand

        current = reconciliation_request(request, identity_pending=True)
        return expand(
            {
                "identity_batch": None,
                "response": {
                    "kind": "finalize",
                    "objects": [],
                    "open_investigations": [],
                    "investigation_decisions": [],
                    "goal_updates": [
                        {
                            "operation": "close",
                            "goal": current.goals[0].handle.token,
                            "standing": "inferred",
                            "close_reason": "achieved",
                            "basis_evidence": [current.trigger_evidence_handles[0].token],
                            "reason": "This fixture source reports the scoped plan complete.",
                        }
                    ],
                },
            }
        )


def setup(connection_factory, tenant, *, new_person=False, search=False):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset(
            {RunCapability.OBJECT_STATE, RunCapability.GOAL}
            | ({RunCapability.SEARCH} if search else set())
        ),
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
    model = CoreProvider()
    return app, ids, viewer, objects, model


@pytest.mark.parametrize("operation", ["add", "revise", "close", "reopen"])
def test_historical_core_review_targets_supported_goal_operations(operation):
    inputs = {
        "trigger_evidence": ["E1"],
        "evidence": [{"handle": "E1", "content": "The scoped plan remains unapproved."}],
        "proposal": {"response": {"goal_updates": [{"operation": operation}]}},
    }
    result = review.feedback(
        inputs,
        {
            "complete": False,
            "reviewed_evidence": ["E1"],
            "gaps": [
                {
                    "goal_index": 0,
                    "goal": None,
                    "evidence": "E1",
                    "quote": "remains unapproved",
                    "reason": "Correct the proposed lifecycle or intent against this scope.",
                }
            ],
        },
    )
    assert result["targets"] == [{"path": "/response/goal_updates/0", "kind": "goal_row"}]


def test_historical_review_schema_preserves_trigger_and_support_scope():
    import jsonschema

    inputs = {
        "trigger_evidence": ["E1", "E2"],
        "evidence": [{"handle": "S1", "content": "A supported earlier commitment."}],
        "proposal": {"response": {"goal_updates": [{"operation": "revise"}]}},
    }
    result = {
        "complete": False,
        "reviewed_evidence": ["E1", "E2"],
        "gaps": [
            {
                "goal_index": 0,
                "goal": None,
                "evidence": "S1",
                "quote": "earlier commitment",
                "reason": "Preserve the supported earlier commitment.",
            }
        ],
    }
    schema = review.schema(inputs)
    jsonschema.Draft202012Validator(schema).validate(result)
    assert review.feedback(inputs, result)["targets"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.Draft202012Validator(schema).validate(
            result | {"reviewed_evidence": ["E1", "E2", "S1"]}
        )


def test_historical_participation_targets_preserve_owner_and_standing():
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


def test_historical_review_codec_requires_exact_trigger_accounting():
    inputs = {
        "trigger_evidence": ["E1", "E2"],
        "evidence": [{"handle": "E1", "content": SOURCE}],
        "proposal": {"response": {"goal_updates": []}},
    }
    with pytest.raises(ValueError, match="every trigger"):
        review.feedback(inputs, {"complete": True, "reviewed_evidence": ["E1"], "gaps": []})
    with pytest.raises(ValueError, match="disagree"):
        review.feedback(inputs, {"complete": False, "reviewed_evidence": ["E1", "E2"], "gaps": []})


@pytest.mark.parametrize("interrupted", [False, True])
@pytest.mark.parametrize("private", [False, True])
@pytest.mark.parametrize("correction", [False, True])
@pytest.mark.parametrize("prior_owner_only", [False, True])
def test_closed_goal_author_participation_preserves_lifecycle_support_and_replay(
    connection_factory, tenant, interrupted, private, correction, prior_owner_only
):
    _participant_correction_workflow(
        connection_factory, tenant, interrupted, private, correction, prior_owner_only, closed=True
    )


@pytest.mark.parametrize("interrupted", [False, True])
@pytest.mark.parametrize("private", [False, True])
def test_active_goal_author_complete_basis_preserves_owner_and_replay(
    connection_factory, tenant, interrupted, private
):
    _participant_correction_workflow(
        connection_factory,
        tenant,
        interrupted,
        private,
        correction=True,
        prior_owner_only=True,
        closed=False,
    )


def _participant_correction_workflow(
    connection_factory, tenant, interrupted, private, correction, prior_owner_only, *, closed
):
    from fyralis.providers.native_joint_wire import expand
    from tests.evidence.conftest import candidate

    app, ids, public, objects, baseline = setup(connection_factory, tenant, search=True)
    if prior_owner_only:
        company = register_object(
            app.objects, tenant, "Rook", "prior-company", kind=ObjectKind.ORGANIZATION
        )
    if correction or prior_owner_only:

        class MistakenInitialParticipant(CoreProvider):
            def propose_atomic_joint_batch(self, *args, **kwargs):
                proposal = super().propose_atomic_joint_batch(*args, **kwargs)
                row = proposal["response"]["goal_updates"][0]
                if prior_owner_only:
                    request = reconciliation_request(args[0], identity_pending=True)
                    row["owner"] = next(
                        o.object.token for o in request.object_catalog if o.canonical_name == "Rook"
                    )
                # Deliberately inject an earlier attribution error. Its immutable
                # publication must survive correction of the current Goal.
                if correction:
                    row["grounded_objects"].append(self.people["Priya"])
                return proposal

        baseline = MistakenInitialParticipant()
    baseline_config = (
        CONFIG.model_copy(update={"company_state_owner_object_id": company.object_id})
        if prior_owner_only
        else CONFIG
    )
    assert SharedIdentityBatchRunner(app, baseline, baseline_config).run(public, ids).acknowledged

    def append_source(key, text, viewer, protected=False):
        source = candidate(tenant, "decisions", key, "1", order=2, content=text).model_copy(
            update={"attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)}
        )
        if protected:
            source = source.model_copy(
                update={
                    "access": source.access.model_copy(
                        update={"required_compartments": frozenset({"private"})}
                    )
                }
            )
        evidence = app.evidence.append_for_identity(source, "held:" + key).evidence
        bind_objects(app.objects, evidence, (objects["Project Lantern"],), viewer)
        return evidence.evidence_id

    if closed:
        completed = append_source(
            "closed-plan", "Project Lantern completed its launch plan.", public
        )
        assert (
            SharedIdentityBatchRunner(app, CloseReportedGoal(), baseline_config)
            .run(public, (completed,))
            .acknowledged
        )
    snapshot = app.retrieval.freeze_snapshot(tenant, public, RunId("before-closed-participant"))
    previous = app.goals.load(
        tenant, public, snapshot, object_ids=(objects["Project Lantern"].object_id,)
    ).goals[0]
    assert previous.status == ("closed" if closed else "active")
    viewer = (
        public.model_copy(update={"compartments": frozenset({"private"})}) if private else public
    )
    text = (
        "Maya requested and approved Project Lantern's launch plan; Owen implemented it. "
        "Priya only attended the discussion and did not request, implement or approve the plan."
        if correction
        else "Priya reviewed Project Lantern's completed launch plan and approved its release scope."
    )
    if prior_owner_only:
        text = "Rook: " + text
    evidence_id = append_source("closed-participant", text, viewer, private)

    class ClosedParticipant(CodexCliProvider):
        supports_atomic_joint_staging = False  # Closed/history terminal control.
        generations = checks = corrections = 0

        def propose_atomic_joint_batch(
            self, request, sources, execute_search, lookup_batch, current_turn, **kwargs
        ):
            self.generations += 1
            current = reconciliation_request(request, identity_pending=True)
            if prior_owner_only:
                from fyralis.providers import IdentityBatchLookup
                from fyralis.semantic_loop import GoalLookupCall

                lookup_batch(
                    IdentityBatchLookup.model_validate_json(
                        json.dumps(
                            {
                                "sources": [{"source": "S1", "names": ["Rook"]}],
                            }
                        )
                    )
                )
                current = reconciliation_request(current_turn(), identity_pending=True)
                owner = next(o.object for o in current.object_catalog if o.canonical_name == "Rook")
                kwargs["lookup_goals"](GoalLookupCall(owner=owner).model_dump(mode="json"))
                current = reconciliation_request(current_turn(), identity_pending=True)
            if not any(g.desired_state == previous.desired_state for g in current.goals):
                from fyralis.semantic_loop import GoalLookupCall

                owner = next(
                    o.object
                    for o in current.object_catalog
                    if o.canonical_name == "Project Lantern"
                )
                kwargs["lookup_goals"](GoalLookupCall(owner=owner).model_dump(mode="json"))
                current = reconciliation_request(current_turn(), identity_pending=True)
            goal = next(g for g in current.goals if g.desired_state == previous.desired_state)
            self.person = next(
                o.object.token for o in current.object_catalog if o.canonical_name == "Priya"
            )
            self.supported_people = [
                o.object.token
                for o in current.object_catalog
                if o.canonical_name in {"Maya", "Owen"}
            ]
            self.prior_basis = [h.token for h in goal.basis_evidence]
            if closed or correction:
                from fyralis.semantic_loop import InlineSearchQuestions

                assert len(self.prior_basis) == len(previous.supporting_evidence_ids)
                # Read the issued predecessor originals through the actual native
                # boundary before proposing to replace a historical attribution.
                delivered = {e.handle.token for e in current.evidence}
                unread = tuple(h for h in self.prior_basis if h not in delivered)
                if unread:
                    execute_search(
                        InlineSearchQuestions(questions=tuple("evidence:" + h for h in unread))
                    )
                refreshed = reconciliation_request(current_turn(), identity_pending=True)
                assert set(self.prior_basis) <= {e.handle.token for e in refreshed.evidence}
                if prior_owner_only:
                    assert goal.owner not in {
                        h for e in refreshed.evidence for h in e.bound_object_handles
                    }
            self.basis = current.trigger_evidence_handles[0].token
            self.revision = {
                "operation": "revise",
                "goal": goal.handle.token,
                "owner": None,
                "desired_state": goal.desired_state,
                "standing": "inferred",
                "grounded_objects": [
                    h.token for h in goal.grounded_objects if h.token != self.person
                ],
                "contextual_objects": self.supported_people if correction else [self.person],
                "basis_evidence": [*self.prior_basis, self.basis],
                "inherit_prior_support": not correction,
                "close_reason": None,
                "reason": "Retain the precise roles established by the source.",
            }
            return expand(
                {
                    "identity_batch": None,
                    "response": {
                        "kind": "finalize",
                        "goal_updates": [self.revision],
                        "open_investigations": [],
                        "investigation_decisions": [],
                        "objects": [
                            {
                                "object": goal.owner.token,
                                "beliefs": [
                                    {
                                        "decision": "current",
                                        "stable_question": "Who reviewed the plan?",
                                        "current_answer": text,
                                        "basis_evidence_handles": [self.basis],
                                        "admission_path": "direct_durable",
                                        "contextual_objects": [self.person],
                                        "consequence": (
                                            "Retains the source's precise participant roles in completed work."
                                        ),
                                    }
                                ],
                                "remove": [],
                            }
                        ],
                    },
                }
            )

        def review_core_goal_participation(self, *args, **kwargs):
            raise AssertionError("retired independent reviewer was invoked")

        def _run_structured_stage(self, **kwargs):
            raise AssertionError("author supplied the valid complete revision")

    model = ClosedParticipant(CodexCliConfig())
    config = CONFIG.model_copy(update={"max_search_rounds": 1}) if correction else CONFIG

    def fault(stage):
        if stage == "after_state_commit":
            raise RuntimeError("interrupt before participant publication")

    if interrupted:
        with pytest.raises(RuntimeError, match="participant publication"):
            SharedIdentityBatchRunner(app, model, config, fault=fault).run(viewer, (evidence_id,))
    runner = SharedIdentityBatchRunner(app, model, config)
    result = runner.run(viewer, (evidence_id,))
    assert result.acknowledged
    current_snapshot = app.retrieval.freeze_snapshot(
        tenant, viewer, RunId("closed-participant-read")
    )
    goal = app.goals.load(tenant, viewer, current_snapshot, goal_ids=(previous.goal_id,)).goals[0]
    assert (
        goal.goal_id,
        goal.desired_state,
        goal.owner_object_id,
        goal.standing,
        goal.status,
        goal.close_reason,
    ) == (
        previous.goal_id,
        previous.desired_state,
        previous.owner_object_id,
        previous.standing,
        previous.status,
        previous.close_reason,
    )
    expected_people = ("Maya", "Owen") if correction else ("Maya", "Owen", "Priya")
    assert set(goal.contextual_object_ids) == {objects[n].object_id for n in expected_people}
    person_goals = app.goals.load(
        tenant, viewer, current_snapshot, object_ids=(objects["Priya"].object_id,)
    ).goals
    if correction:
        assert objects["Priya"].object_id in previous.grounded_object_ids
        assert objects["Priya"].object_id not in goal.grounded_object_ids
        assert person_goals == ()
    else:
        assert person_goals == (goal,)
    assert set(goal.supporting_evidence_ids) == {*previous.supporting_evidence_ids, evidence_id}
    history = app.goals.history(
        tenant,
        viewer,
        current_snapshot,
        goal_id=goal.goal_id,
        publication_sequence=goal.publication_sequence,
    )
    assert history[1] == previous and goal.version == previous.version + 1
    assert runner.run(viewer, (evidence_id,)).replayed
    assert (model.generations, model.checks, model.corrections) == (1, 0, 0)
    if private:
        public_snapshot = app.retrieval.freeze_snapshot(tenant, public, RunId("private-head-read"))
        assert not app.goals.load(tenant, public, public_snapshot, goal_ids=(goal.goal_id,)).goals


def test_same_author_person_creation_publishes_canonical_goal_links(connection_factory, tenant):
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
    assert (model.generations, model.checks, model.corrections) == (1, 0, 0)


def test_author_supplied_roles_publish_person_lookup_and_cold_replay(connection_factory, tenant):
    app, ids, viewer, objects, model = setup(connection_factory, tenant)
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    result = runner.run(viewer, ids)
    assert result.acknowledged
    assert (model.generations, model.checks, model.corrections) == (1, 0, 0)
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
    assert (model.generations, model.checks, model.corrections) == (1, 0, 0)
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

    app, ids, viewer, objects, historical = setup(connection_factory, tenant, search=True)
    assert SharedIdentityBatchRunner(app, historical, CONFIG).run(viewer, ids).acknowledged
    snapshot = app.retrieval.freeze_snapshot(tenant, viewer, RunId("before-participant"))
    previous = app.goals.load(
        tenant, viewer, snapshot, owner_object_ids=(objects["Project Lantern"].object_id,)
    ).goals[0]
    source = candidate(tenant, "decisions", "participant-followup", "1", order=2, content=SOURCE)
    source = source.model_copy(
        update={"attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)}
    )
    evidence = app.evidence.append_for_identity(source, "held:participant-followup").evidence
    bind_objects(app.objects, evidence, (objects["Project Lantern"],), viewer)

    class ReviseParticipant(CoreProvider):
        def propose_atomic_joint_batch(self, request, sources, *args, **kwargs):
            proposal = super().propose_atomic_joint_batch(request, sources, *args, **kwargs)
            current = reconciliation_request(request, identity_pending=True)
            existing = next(g for g in current.goals if g.desired_state == previous.desired_state)
            from fyralis.semantic_loop import InlineSearchQuestions

            args[0](
                InlineSearchQuestions(questions=("evidence:" + existing.basis_evidence[0].token,))
            )
            row = proposal["response"]["goal_updates"][0]
            row.update(
                operation="revise",
                goal=existing.handle.token,
                owner=None,
                desired_state=previous.desired_state,
                inherit_prior_support=True,
            )
            return proposal

    model = ReviseParticipant()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    result = runner.run(viewer, (evidence.evidence_id,))
    assert result.acknowledged
    after = app.retrieval.freeze_snapshot(tenant, viewer, RunId("after-participant"))
    current = app.goals.load(tenant, viewer, after, object_ids=(objects["Maya"].object_id,)).goals[
        0
    ]
    assert (current.goal_id, current.owner_object_id, current.desired_state, current.standing) == (
        previous.goal_id,
        previous.owner_object_id,
        previous.desired_state,
        previous.standing,
    )
    assert current.version == previous.version + 1
    assert set(current.contextual_object_ids) == {
        objects["Maya"].object_id,
        objects["Owen"].object_id,
    }
    assert set(previous.supporting_evidence_ids) <= set(current.supporting_evidence_ids)
    assert runner.run(viewer, (evidence.evidence_id,)).replayed
    assert (model.generations, model.checks, model.corrections) == (1, 0, 0)


def test_omitted_goal_is_not_mechanically_invented_or_sent_to_another_model(
    connection_factory, tenant
):
    app, ids, viewer, _, _ = setup(connection_factory, tenant)

    class OmittedGoal(CoreProvider):
        def propose_atomic_joint_batch(self, request, sources, *args, **kwargs):
            proposal = super().propose_atomic_joint_batch(request, sources, *args, **kwargs)
            owner = proposal["response"]["goal_updates"].pop()["owner"]
            proposal["response"]["objects"] = [
                {
                    "object": owner,
                    "beliefs": [
                        {
                            "decision": "current",
                            "stable_question": "What launch work was requested?",
                            "current_answer": SOURCE,
                            "admission_path": "direct_durable",
                            "basis_evidence_handles": [self.basis],
                            "contextual_objects": [],
                            "consequence": "Retain source-backed knowledge despite missing Goal selection.",
                        }
                    ],
                    "remove": [],
                }
            ]
            from fyralis.providers.native_joint_wire import expand

            return expand(proposal)

    model = OmittedGoal()
    result = SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids)
    assert result.acknowledged
    assert result.batch.terminal_outcome.goal_receipt is None
    assert (model.generations, model.checks, model.corrections) == (1, 0, 0)
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM semantic_runs.goal_versions").fetchone() == (0,)
        assert c.execute(
            "SELECT statement FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone() == (SOURCE,)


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
                        "quote": (
                            "Maya requested the plan from Owen and must approve its release scope."
                        ),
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
