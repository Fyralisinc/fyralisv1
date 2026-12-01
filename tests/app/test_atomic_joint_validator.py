"""The new native contract publishes one accepted joint decision atomically."""

import copy
import json

import pytest
from pydantic import ValidationError

from fyralis.app.shared_identity_batch import (
    SharedIdentityBatchRunner,
    _BatchSession,
    _canonical_call_targets,
    _link_initial_candidates,
    _validation_targets,
)
from fyralis.providers import IdentityBatchLookup, IdentityWireBatchDecisions
from fyralis.semantic_loop import (
    BeliefReconciliationOutput,
    InvestigateCall,
    RunCapability,
    SemanticTurnResponse,
    reconciliation_request,
)
from fyralis.semantic_loop.belief_reconciliation import JointResponsePathError
from tests.providers.shared_identity_fixture import SharedFixture
from tests.retrieval.conftest import register_object
from tests.support.app_shared_identity_batch import CONFIG, counts, staged
from tests.support.providers_shared_identity_core import final


def test_rejections_select_only_exact_existing_rows() -> None:
    previous = {"identity_batch": None, **final("N2")}
    error = JointResponsePathError(
        "joint State requires an accepted new Object with empty State",
        "/response/objects/0/object",
        "object_owner",
    )
    assert _validation_targets(error, previous) == [
        {"path": "/response/objects/0/object", "kind": "object_owner"}
    ]
    assert (
        _validation_targets(
            JointResponsePathError("bad", "/response/objects/2/object", "object_owner"),
            previous,
        )
        == []
    )

    fixture = SharedFixture()
    request = reconciliation_request(fixture.turn, identity_pending=True)
    opening = InvestigateCall(
        focus_objects=(fixture.object,),
        question="What blocks access?",
        materiality="Access matters.",
        resolution_need="A partner decision.",
        seed_evidence_handles=(request.evidence[0].handle,),
    )
    response = SemanticTurnResponse(calls=(opening,))
    output = BeliefReconciliationOutput(open_investigations=(opening,))
    previous["response"]["open_investigations"] = [
        {
            "question": "What blocks access?",
            "seed_evidence_handles": ["h_trigger"],
        }
    ]
    assert _canonical_call_targets(
        ("semantic_repair[1]|call_1:invalid_investigation_request[novelty]",),
        response,
        output,
        previous,
        previous,
    ) == [{"path": "/response/open_investigations/0", "kind": "opening_row"}]
    assert (
        _canonical_call_targets(
            ("invalid_investigation_request",),
            response,
            output,
            previous,
            previous,
        )
        == []
    )
    second = opening.model_copy(update={"question": "What else blocks access?"})
    previous["response"]["open_investigations"].append(
        {
            "question": "What else blocks access?",
            "seed_evidence_handles": ["h_trigger"],
        }
    )
    assert _canonical_call_targets(
        (
            "semantic_repair[1,2]|call_1:invalid_investigation_request[one],"
            "call_2:invalid_investigation_request[two]",
        ),
        SemanticTurnResponse(calls=(opening, second)),
        BeliefReconciliationOutput(open_investigations=(opening, second)),
        previous,
        previous,
    ) == [
        {"path": "/response/open_investigations/0", "kind": "opening_row"},
        {"path": "/response/open_investigations/1", "kind": "opening_row"},
    ]


def test_invalid_identity_wire_keeps_its_exact_proposal_target() -> None:
    previous = {
        "identity_batch": {
            "sources": [
                {
                    "source": "S1",
                    "decisions": {
                        "proposals": [
                            {
                                "action": "invented",
                                "mention": {
                                    "text": "Lantern",
                                    "passage": "S1/P1",
                                    "quote": None,
                                    "occurrence": 1,
                                },
                                "targets": [],
                                "local_id": None,
                                "name": None,
                                "kind": None,
                                "support": [],
                                "reason": "A named project.",
                                "author_fallback": False,
                            }
                        ]
                    },
                }
            ],
            "finish": True,
        },
        **final(),
    }
    with pytest.raises(ValidationError) as error:
        IdentityWireBatchDecisions.model_validate_json(json.dumps(previous["identity_batch"]))
    assert _validation_targets(error.value, previous) == [
        {
            "path": "/identity_batch/sources/0/decisions/proposals/0",
            "kind": "identity_proposal",
        }
    ]


class AtomicProposalModel:
    supports_identity_selectors = True
    supports_atomic_joint_submission = True

    def __init__(self) -> None:
        self.calls = 0

    def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
        self.calls += 1
        assert sources[0]["passages"]
        assert kwargs["repair_feedback"] is None
        source = reconciliation_request(request, identity_pending=True)
        basis = source.evidence[0].handle.token
        proposal = final("S1/N1")
        response = proposal["response"]
        response.pop("investigation_assessment")
        response.pop("no_change_evidence_handles")
        response["objects"][0]["beliefs"][0].update(
            current_answer="Project Lantern's delivery milestone is August 7.",
            basis_evidence_handles=[basis],
            contextual_objects=[],
        )
        response["goal_updates"] = [
            {
                "operation": "add",
                "goal": None,
                "owner": "S1/N1",
                "desired_state": "Deliver Project Lantern by August 7.",
                "standing": "inferred",
                "grounded_objects": ["S1/N1"],
                "contextual_objects": [],
                "basis_evidence": [basis],
                "inherit_prior_support": False,
                "close_reason": None,
                "reason": "The source states the delivery outcome.",
            }
        ]
        proposal["identity_batch"] = {
            "sources": [
                {
                    "source": "S1",
                    "decisions": {
                        "proposals": [
                            {
                                "action": "create",
                                "mention": {
                                    "text": "Project Lantern",
                                    "passage": sources[0]["passages"][0]["handle"],
                                },
                                "targets": [],
                                "local_id": "N1",
                                "name": "Project Lantern",
                                "kind": "project",
                                "support": [],
                                "reason": "The source introduces a continuing project.",
                                "author_fallback": False,
                            }
                        ]
                    },
                }
            ],
            "finish": True,
        }
        return proposal


SOURCE = (
    "Start Project Lantern, our continuing recovery engine. Its delivery milestone is August 7."
)


def test_initial_candidate_links_keep_local_selectors_and_define_names_once() -> None:
    card = {
        "trigger": {
            "author_candidate": {"selector": "S1/C1", "name": "Maya", "kind": "person"},
            "prior_bindings": [
                {"candidates": [{"selector": "S1/C1", "name": "Maya", "kind": "person"}]}
            ],
        },
        "context": [],
        "initial_exact_candidates": [
            {"selector": "S1/C1", "name": "Maya", "kind": "person"},
            {"selector": "S1/C2", "name": "Other", "kind": "project"},
        ],
        "initial_affiliation_candidates": [],
    }
    candidates = {
        "S1/C1": {"selector": "S1/C1", "name": "Maya", "kind": "person"},
        "S1/C2": {"selector": "S1/C2", "name": "Other", "kind": "project"},
    }
    _link_initial_candidates(card, candidates, {"S1/C1": "o_maya"})
    assert card["candidate_links"] == [
        {"selector": "S1/C1", "object": "o_maya"},
        {"selector": "S1/C2", "name": "Other", "kind": "project"},
    ]
    assert card["initial_exact_candidates"] == ["S1/C1", "S1/C2"]
    assert card["trigger"]["author_candidate"] == "S1/C1"
    assert card["trigger"]["prior_bindings"][0]["candidates"] == ["S1/C1"]


def test_atomic_initial_candidate_link_uses_issued_catalog_handle(
    connection_factory, tenant
) -> None:
    from fyralis.objects import ObjectKind

    app, ids, viewer = staged(connection_factory, tenant, ("Jessica Payne joined the review.",))
    register_object(app.objects, tenant, "Jessica Payne", "jessica-person", kind=ObjectKind.PERSON)

    class Captured(Exception):
        pass

    class Model:
        supports_identity_selectors = True
        supports_atomic_joint_submission = True

        def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
            card = sources[0]
            assert card["initial_exact_candidates"] == ["S1/C1"]
            assert card["candidate_links"] == [
                {
                    "selector": "S1/C1",
                    "object": next(
                        item.object.token
                        for item in reconciliation_request(
                            request, identity_pending=True
                        ).object_catalog
                        if item.canonical_name == "Jessica Payne"
                    ),
                }
            ]
            raise Captured

    with pytest.raises(Captured):
        SharedIdentityBatchRunner(app, Model(), CONFIG).run(viewer, ids)


class QuoteFirstAtomicModel(AtomicProposalModel):
    def __init__(self, connect) -> None:
        super().__init__()
        self.connect = connect
        self.initial_objects = counts(connect)[0]

    def propose_atomic_joint_batch(self, *args, **kwargs):
        feedback = kwargs.get("repair_feedback")
        if self.calls:
            assert feedback["code"] == "identity_passage_required"
            assert counts(self.connect)[0] == self.initial_objects
        kwargs["repair_feedback"] = None
        proposal = super().propose_atomic_joint_batch(*args, **kwargs)
        if self.calls == 1:
            mention = proposal["identity_batch"]["sources"][0]["decisions"]["proposals"][0][
                "mention"
            ]
            mention.pop("passage")
            mention["quote"] = SOURCE
        return proposal


class TwoRepairAtomicModel(AtomicProposalModel):
    def propose_atomic_joint_batch(self, *args, **kwargs):
        feedback = kwargs.get("repair_feedback")
        if self.calls == 1:
            assert feedback["code"] == "identity_passage_required"
        if self.calls == 2:
            assert feedback["code"] == "identity_rejected"
        kwargs["repair_feedback"] = None
        proposal = super().propose_atomic_joint_batch(*args, **kwargs)
        mention = proposal["identity_batch"]["sources"][0]["decisions"]["proposals"][0]["mention"]
        if self.calls == 1:
            mention.pop("passage")
            mention["quote"] = SOURCE
        elif self.calls == 2:
            mention["text"] = "Project LanternX"
        return proposal


def test_local_review_request_for_full_context_reaches_full_correction(connection_factory, tenant):
    from fyralis.objects import ObjectKind

    class Model(AtomicProposalModel):
        reviews = 0

        def propose_atomic_joint_batch(self, *args, **kwargs):
            feedback = kwargs["repair_feedback"]
            if self.calls:
                assert feedback["code"] == "proposal_review_requires_full_repair"
                assert feedback["targets"]  # Old targets must not send us back to local review.
            kwargs["repair_feedback"] = None
            proposal = super().propose_atomic_joint_batch(*args, **kwargs)
            if self.calls == 1:
                proposal["identity_batch"] = None
            return proposal

        def review_atomic_joint_proposal(self, request, proposal, feedback):
            self.reviews += 1
            assert self.reviews == 1
            assert feedback["code"] == "joint_response_invalid"
            return None  # The real provider maps full_repair_required=true to None.

    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    company = register_object(
        app.objects, tenant, "AlpenLabs", "fallback-company", kind=ObjectKind.ORGANIZATION
    )
    config = CONFIG.model_copy(update={"company_state_owner_object_id": company.object_id})
    model = Model()
    runner = SharedIdentityBatchRunner(app, model, config)
    assert runner.run(viewer, ids).acknowledged
    assert model.calls == 2 and model.reviews == 1
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.goal_versions"
        ).fetchone() == (1,)
    assert runner.run(viewer, ids).replayed
    assert model.calls == 2 and model.reviews == 1


class ContextualAtomicModel(AtomicProposalModel):
    def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
        found = lookup(
            IdentityBatchLookup.model_validate_json('{"sources":[{"source":"S1","names":["OL"]}]}')
        )
        assert found["sources"][0]["candidates"]
        visible = current()
        partner = next(
            item.handle.token
            for item in visible.context.resolved_objects
            if item.canonical_name == "OL"
        )
        proposal = super().propose_atomic_joint_batch(
            request, sources, search, lookup, current, **kwargs
        )
        proposal["response"]["objects"][0]["beliefs"][0]["contextual_objects"] = [partner]
        proposal["response"]["goal_updates"][0]["contextual_objects"] = [partner]
        return proposal


def test_atomic_joint_commit_and_replay(connection_factory, tenant):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    model = AtomicProposalModel()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    result = runner.run(viewer, ids)
    assert result.acknowledged
    assert model.calls == 1
    assert result.batch.terminal_outcome is not None
    assert result.batch.terminal_outcome.goal_receipt is not None
    assert result.batch.terminal_outcome.object_state_receipt is not None
    assert runner.run(viewer, ids).replayed
    assert model.calls == 1


@pytest.mark.parametrize(
    "fault_stage",
    ("after_identity_checkpoint", "after_state_commit", "after_batch_receipt"),
)
def test_atomic_joint_fault_rolls_back_identity_state_goal_and_route(
    connection_factory, tenant, fault_stage
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    before = counts(connection_factory)

    def fault(stage: str) -> None:
        if stage == fault_stage:
            raise RuntimeError("injected publication failure")

    with pytest.raises(RuntimeError, match="injected publication failure"):
        SharedIdentityBatchRunner(app, AtomicProposalModel(), CONFIG, fault=fault).run(viewer, ids)
    after = counts(connection_factory)
    assert after == before
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.goal_versions"
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone() == (0,)


def test_atomic_joint_replays_saved_candidate_after_publication_fault(connection_factory, tenant):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    model = AtomicProposalModel()

    def fault(stage: str) -> None:
        if stage == "after_identity_checkpoint":
            raise RuntimeError("injected publication failure")

    with pytest.raises(RuntimeError, match="injected publication failure"):
        SharedIdentityBatchRunner(app, model, CONFIG, fault=fault).run(viewer, ids)
    assert model.calls == 1
    result = SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids)
    assert result.acknowledged
    assert model.calls == 1


def test_atomic_joint_rejects_legacy_quote_then_repairs_without_partial_identity(
    connection_factory, tenant
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    model = QuoteFirstAtomicModel(connection_factory)
    result = SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids)
    assert result.acknowledged
    assert model.calls == 2


def test_atomic_joint_can_repair_two_distinct_errors_within_three_call_allowance(
    connection_factory, tenant
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    before = counts(connection_factory)
    model = TwoRepairAtomicModel()
    result = SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids)
    assert result.acknowledged
    assert model.calls == 3
    assert counts(connection_factory)[0] == before[0] + 1
    assert counts(connection_factory)[2] == [("published",)]


def test_atomic_joint_repairs_repeated_identity_mention_without_rewriting_goals(
    connection_factory, tenant
):
    repeated = SOURCE + " Project Lantern remains the delivery project."
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (repeated,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )

    class LocalIdentityRepair(AtomicProposalModel):
        def __init__(self):
            super().__init__()
            self.repairs = 0

        def review_atomic_joint_proposal(self, request, previous, feedback):
            self.repairs += 1
            assert feedback["code"] == "identity_rejected"
            assert feedback["issues"][0]["path"][-1] == "mention"
            amended = copy.deepcopy(previous)
            amended["identity_batch"]["sources"][0]["decisions"]["proposals"][0]["mention"][
                "occurrence"
            ] = 1
            return amended

    model = LocalIdentityRepair()
    result = SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids)
    assert result.acknowledged
    assert (model.calls, model.repairs) == (1, 1)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.goal_versions"
        ).fetchone() == (1,)


def test_atomic_joint_repairs_invalid_state_owner_without_rewriting_siblings(
    connection_factory, tenant
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )

    class LocalOwnerRepair(AtomicProposalModel):
        def __init__(self):
            super().__init__()
            self.repairs = 0

        def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
            proposal = super().propose_atomic_joint_batch(
                request, sources, search, lookup, current, **kwargs
            )
            proposal["response"]["objects"][0]["object"] = "unissued_local"
            return proposal

        def review_atomic_joint_proposal(self, request, previous, feedback):
            self.repairs += 1
            assert feedback["code"] == "joint_response_invalid"
            assert feedback["targets"] == [
                {
                    "path": "/response/objects/0/object",
                    "kind": "object_owner",
                }
            ]
            amended = copy.deepcopy(previous)
            amended["response"]["objects"][0]["object"] = "S1/N1"
            return amended

    model = LocalOwnerRepair()
    result = SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids)
    assert result.acknowledged
    assert (model.calls, model.repairs) == (1, 1)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.goal_versions"
        ).fetchone() == (1,)


@pytest.mark.parametrize(
    ("unissued", "field"),
    [
        ("h_o1", "contextual_objects"),
        ("h_chainflow", "contextual_objects"),
        ("ih_1", "investigation_decisions"),
        ("ih_cad705abb6540a6a429acc5025066dbb", "investigation_decisions"),
    ],
)
def test_atomic_joint_corrects_unissued_reference_before_publication_and_replays(
    connection_factory, tenant, unissued, field
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )

    class ContextRepair(AtomicProposalModel):
        def __init__(self):
            super().__init__()
            self.repairs = 0

        def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
            if kwargs["repair_feedback"] is not None:
                self.repairs += 1
                feedback = kwargs["repair_feedback"]
                assert feedback["code"] == "joint_response_invalid"
                if field == "contextual_objects":
                    assert "unissued opaque handle" in feedback["error"]
                else:
                    assert unissued in feedback["error"]
                    assert "investigation_decisions[0].investigation" in feedback["error"]
                    assert feedback["requires_inquiry_lookup"]
                    assert feedback["targets"] == [
                        {
                            "path": "/response/investigation_decisions/0",
                            "kind": "investigation_decision_row",
                        }
                    ]
                with connection_factory() as connection:
                    assert connection.execute(
                        "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
                    ).fetchone() == (0,)
                    assert connection.execute(
                        "SELECT count(*) FROM semantic_runs.goal_versions"
                    ).fetchone() == (0,)
                amended = copy.deepcopy(self.previous)
                if field == "contextual_objects":
                    amended["response"]["objects"][0]["beliefs"][0][field] = []
                else:
                    amended["response"][field] = []
                return amended
            proposal = super().propose_atomic_joint_batch(
                request, sources, search, lookup, current, **kwargs
            )
            if field == "contextual_objects":
                proposal["response"]["objects"][0]["beliefs"][0][field] = [unissued]
            else:
                basis = proposal["response"]["objects"][0]["beliefs"][0]["basis_evidence_handles"]
                proposal["response"][field] = [
                    {
                        "investigation": unissued,
                        "disposition": "keep_open",
                        "reason": "The milestone remains unresolved.",
                        "evidence_handles": basis,
                        "working_state": "The source states August 7.",
                        "next_needed": "Delivery evidence.",
                        "durability": "local_only",
                    }
                ]
            self.previous = copy.deepcopy(proposal)
            return proposal

    model = ContextRepair()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    result = runner.run(viewer, ids)
    assert result.acknowledged
    assert (model.calls, model.repairs) == (1, 1)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.goal_versions"
        ).fetchone() == (1,)
    replay = runner.run(viewer, ids)
    assert replay.acknowledged and replay.replayed
    assert (model.calls, model.repairs) == (1, 1)


def test_atomic_joint_repairs_identity_passage_with_its_source_card(connection_factory, tenant):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )

    class LocalPassageRepair(AtomicProposalModel):
        def __init__(self):
            super().__init__()
            self.repairs = 0

        def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
            proposal = super().propose_atomic_joint_batch(
                request, sources, search, lookup, current, **kwargs
            )
            mention = proposal["identity_batch"]["sources"][0]["decisions"]["proposals"][0][
                "mention"
            ]
            mention["passage"] = None
            mention["quote"] = "Project Lantern"
            return proposal

        def review_atomic_joint_proposal(self, request, previous, feedback):
            self.repairs += 1
            assert feedback["code"] == "identity_passage_required"
            assert feedback["targets"] == [
                {
                    "path": "/identity_batch/sources/0/decisions/proposals/0/mention",
                    "kind": "identity_mention",
                }
            ]
            assert feedback["source_cards"][0]["source"] == "S1"
            amended = copy.deepcopy(previous)
            mention = amended["identity_batch"]["sources"][0]["decisions"]["proposals"][0][
                "mention"
            ]
            mention["passage"] = feedback["source_cards"][0]["passages"][0]["handle"]
            mention["quote"] = None
            return amended

    model = LocalPassageRepair()
    result = SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids)
    assert result.acknowledged
    assert (model.calls, model.repairs) == (1, 1)


def test_atomic_joint_repairs_unsupported_goal_owner_without_rewriting_state(
    connection_factory, tenant
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    register_object(app.objects, tenant, "OL", "atomic-goal-owner-ol")

    class LocalGoalRepair(ContextualAtomicModel):
        def __init__(self):
            super().__init__()
            self.repairs = 0

        def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
            proposal = super().propose_atomic_joint_batch(
                request, sources, search, lookup, current, **kwargs
            )
            proposal["response"]["goal_updates"][0]["owner"] = proposal["response"]["goal_updates"][
                0
            ]["contextual_objects"][0]
            return proposal

        def review_atomic_joint_proposal(self, request, previous, feedback):
            self.repairs += 1
            assert feedback["code"] == "canonical_admission_rejected"
            assert feedback["errors"] == ("goal_object_not_grounded",)
            assert feedback["goal_rows"][0]["index"] == 0
            amended = copy.deepcopy(previous)
            amended["response"]["goal_updates"][0]["owner"] = "S1/N1"
            return amended

    model = LocalGoalRepair()
    result = SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids)
    assert result.acknowledged
    assert (model.calls, model.repairs) == (1, 1)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.goal_versions"
        ).fetchone() == (1,)


@pytest.mark.parametrize("request_full_repair", (False, True))
@pytest.mark.parametrize("unchanged_review", (False, True))
@pytest.mark.parametrize("interrupted", (False, True))
def test_new_state_context_uses_saved_proposal_review_and_full_validation(
    connection_factory, tenant, monkeypatch, request_full_repair, unchanged_review, interrupted
):
    from tests.evidence.conftest import candidate

    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    assert (
        SharedIdentityBatchRunner(app, AtomicProposalModel(), CONFIG).run(viewer, ids).acknowledged
    )
    later = candidate(
        tenant,
        "decisions",
        "atomic-context-review",
        "1",
        order=2,
        content="Project Lantern's delivery milestone moved to August 9.",
    ).model_copy(
        update={"attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)}
    )
    later_id = app.evidence.append_for_identity(
        later, "held:atomic-context-review"
    ).evidence.evidence_id
    before_review = counts(connection_factory)[:2]
    with connection_factory() as connection:
        before_state = connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone()[0]
    with connection_factory() as connection:
        prior_entry = connection.execute(
            "SELECT entry_id FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone()[0]
    original_turn = _BatchSession.turn
    original_apply = _BatchSession.apply

    def turn_with_initial_routing_miss(self):
        turn = original_turn(self)
        if getattr(self, "_test_identity_applied", False):
            return turn
        return turn.model_copy(
            update={
                "object_local_states": tuple(
                    owner.model_copy(update={"entries": ()}) for owner in turn.object_local_states
                ),
                "required_state_review_entry_handles": (),
            }
        )

    def mark_identity_applied(self, decisions, **kwargs):
        result = original_apply(self, decisions, **kwargs)
        self._test_identity_applied = bool(result.get("state_ready"))
        return result

    monkeypatch.setattr(_BatchSession, "turn", turn_with_initial_routing_miss)
    monkeypatch.setattr(_BatchSession, "apply", mark_identity_applied)

    class ContextReviewModel:
        supports_identity_selectors = True
        supports_atomic_joint_submission = True

        def __init__(self):
            self.full_calls = 0
            self.review_calls = 0
            self.core_packets = []

        def review_core_goal_participation(self, inputs):
            self.core_packets.append(copy.deepcopy(inputs))
            raise AssertionError("Author-only validation invoked an independent reviewer")

        def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
            self.full_calls += 1
            feedback = kwargs["repair_feedback"]
            if self.full_calls == 1:
                assert feedback is None
            else:
                assert feedback["code"] == "proposal_review_requires_full_repair"
            card = sources[0]
            projected = reconciliation_request(request, identity_pending=True)
            lantern = next(
                item.object.token
                for item in projected.object_catalog
                if item.canonical_name == "Project Lantern"
            )
            owner = next(link for link in card["candidate_links"] if link.get("object") == lantern)
            basis = projected.trigger_evidence_handles[0]
            proposal = {"identity_batch": None, **final(owner["object"])}
            response = proposal["response"]
            response.pop("investigation_assessment")
            response.pop("no_change_evidence_handles")
            response["objects"][0]["beliefs"][0].update(
                current_answer="Project Lantern's delivery milestone is August 9.",
                basis_evidence_handles=[basis.token],
                contextual_objects=[],
            )
            if unchanged_review:
                response["objects"][0]["beliefs"][0].update(
                    belief=prior_entry,
                    stable_question=None,
                )
            if feedback is not None:
                response["objects"][0]["beliefs"][0].update(
                    belief=feedback["new_state"][0]["belief"]["token"],
                    stable_question=None,
                )
            response["goal_updates"] = []
            proposal["identity_batch"] = {
                "sources": [
                    {
                        "source": card["source"],
                        "decisions": {
                            "proposals": [
                                {
                                    "action": "match",
                                    "mention": {
                                        "text": "Project Lantern",
                                        "passage": card["passages"][0]["handle"],
                                    },
                                    "targets": [owner["selector"]],
                                    "local_id": None,
                                    "name": None,
                                    "kind": None,
                                    "support": [],
                                    "reason": "The source continues the same project.",
                                    "author_fallback": False,
                                }
                            ]
                        },
                    }
                ],
                "finish": True,
            }
            if feedback is not None:
                # A real full regeneration has no in-process memory of the rolled-back
                # identity matches. Preserve them from the actual supplied rejection,
                # rather than reconstructing them from this fixture's hidden state.
                proposal["identity_batch"] = copy.deepcopy(
                    feedback["rejected_proposal"]["identity_batch"]
                )
                assert proposal["identity_batch"] is not None
            return proposal

        def review_atomic_joint_proposal(self, request, previous, feedback):
            self.review_calls += 1
            assert feedback["code"] == "new_context_requires_review"
            assert len(feedback["new_state"]) == 1
            assert counts(connection_factory)[:2] == before_review
            with connection_factory() as connection:
                assert (
                    connection.execute(
                        "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
                    ).fetchone()[0]
                    == before_state
                )
            if request_full_repair:
                return None
            amended = copy.deepcopy(previous)
            belief = amended["response"]["objects"][0]["beliefs"][0]
            belief["belief"] = feedback["new_state"][0]["belief"]["token"]
            belief["stable_question"] = None
            return amended

    model = ContextReviewModel()
    if interrupted:
        from fyralis.app import shared_identity_batch as native

        original_guard = native._new_unreviewed_state
        held_once = False

        def interrupted_guard(*args, **kwargs):
            nonlocal held_once
            result = original_guard(*args, **kwargs)
            if result and not held_once:
                held_once = True
                raise RuntimeError("interrupted before new-context validation")
            return result

        monkeypatch.setattr(native, "_new_unreviewed_state", interrupted_guard)
        with pytest.raises(RuntimeError, match="before new-context validation"):
            SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, (later_id,))
        assert model.core_packets == []
    result = SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, (later_id,))
    assert result.acknowledged
    assert (model.full_calls, model.review_calls) == (
        2 if request_full_repair else 1,
        1,
    )
    with connection_factory() as connection:
        versions = connection.execute(
            "SELECT entry_version, statement FROM "
            "semantic_runs.object_local_state_entry_versions ORDER BY entry_version"
        ).fetchall()
    assert versions[-1] == (2, "Project Lantern's delivery milestone is August 9.")
    assert model.core_packets == []  # No separate review, even after mechanical correction.
    calls = (model.full_calls, model.review_calls)
    assert SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, (later_id,)).replayed
    assert (model.full_calls, model.review_calls) == calls
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone()[0] == len(versions)


def test_atomic_joint_accepts_visible_contextual_participant_absent_from_source(
    connection_factory, tenant
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    partner = register_object(app.objects, tenant, "OL", "atomic-contextual-ol")
    model = ContextualAtomicModel()
    result = SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids)
    assert result.acknowledged
    assert model.calls == 1
    with connection_factory() as connection:
        goal = connection.execute(
            "SELECT contextual_object_ids FROM semantic_runs.goal_versions"
        ).fetchone()
        state = connection.execute(
            "SELECT contextual_object_ids FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone()
    assert goal[0] == [str(partner.object_id)]
    assert state[0] == [str(partner.object_id)]


def test_atomic_joint_goal_writer_failure_rolls_back_earlier_identity_and_state(
    connection_factory, tenant
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    before = counts(connection_factory)
    with connection_factory() as connection:
        connection.execute(
            """CREATE FUNCTION semantic_runs.reject_atomic_goal() RETURNS trigger
            LANGUAGE plpgsql AS $$ BEGIN
              RAISE EXCEPTION 'injected goal writer failure';
            END $$"""
        )
        connection.execute(
            """CREATE TRIGGER reject_atomic_goal BEFORE INSERT
            ON semantic_runs.goal_versions FOR EACH ROW
            EXECUTE FUNCTION semantic_runs.reject_atomic_goal()"""
        )
    with pytest.raises(Exception, match="injected goal writer failure"):
        SharedIdentityBatchRunner(app, AtomicProposalModel(), CONFIG).run(viewer, ids)
    assert counts(connection_factory) == before
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone() == (0,)


def test_exhausted_joint_correction_settles_and_explicit_reassessment_completes(
    connection_factory, tenant
):
    from fyralis.app.source_reassessment import stage_source_reassessment
    from fyralis.workflows import AssimilationStatus

    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )

    class RepeatedMistake(AtomicProposalModel):
        def propose_atomic_joint_batch(self, *args, **kwargs):
            kwargs["repair_feedback"] = None
            proposal = super().propose_atomic_joint_batch(*args, **kwargs)
            proposal["response"]["objects"][0]["object"] = "S1/N2"
            return proposal

    model = RepeatedMistake()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    with pytest.raises(ValueError, match="rejected after two repairs"):
        runner.run(viewer, ids)
    with connection_factory() as connection:
        batch_id, status = connection.execute(
            "SELECT batch_id,status FROM workflow_assimilation.batches"
        ).fetchone()
    assert status == "failed"
    failed = app.assimilation_batches.get_batch(tenant, batch_id)
    assert failed.status == AssimilationStatus.FAILED and model.calls == 3
    assert counts(connection_factory)[:2] == (0, 0)
    replay = runner.run(viewer, ids)
    assert replay.acknowledged and replay.replayed
    assert replay.batch == failed and model.calls == 3
    assert app.assimilation_batches.get_batch(tenant, batch_id) == failed

    routes = stage_source_reassessment(
        connection_factory,
        viewer,
        original_event_ids=tuple(m.event_id for m in failed.members),
        command_id="explicit-corrected-joint-reassessment",
    )
    corrected = AtomicProposalModel()
    recovery = SharedIdentityBatchRunner(app, corrected, CONFIG)
    result = recovery.run(viewer, ids, route_event_ids=routes)
    assert result.acknowledged and result.batch.status == AssimilationStatus.COMPLETE
    assert result.batch.batch_id != failed.batch_id and corrected.calls == 1
    assert result.batch.terminal_outcome.object_state_receipt
    assert result.batch.terminal_outcome.goal_receipt
    assert app.assimilation_batches.get_batch(tenant, batch_id) == failed
    before = counts(connection_factory)
    assert recovery.run(viewer, ids, route_event_ids=routes).replayed
    assert corrected.calls == 1 and counts(connection_factory) == before


def test_native_search_uses_delivered_evidence_without_rebuilding_state_for_novelty(
    connection_factory, tenant, monkeypatch
):
    from fyralis.semantic_loop import InlineSearchQuestions

    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset(
            {RunCapability.SEARCH, RunCapability.OBJECT_STATE, RunCapability.GOAL}
        ),
    )
    previews = 0
    original = app.semantic_loop.preview_identity_turn

    def preview(request, **kwargs):
        nonlocal previews
        previews += 1
        return original(request, **kwargs)

    monkeypatch.setattr(app.semantic_loop, "preview_identity_turn", preview)

    class SearchModel(AtomicProposalModel):
        def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
            before = previews
            result = search(
                InlineSearchQuestions(questions=("Project Lantern delivery milestone",))
            )
            assert previews == before, "Evidence novelty must use the already-delivered boundary"
            assert result.remaining_search_rounds == CONFIG.max_search_rounds - 1
            return super().propose_atomic_joint_batch(
                request, sources, search, lookup, current, **kwargs
            )

    model = SearchModel()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    result = runner.run(viewer, ids)
    assert result.acknowledged and result.batch.terminal_outcome.object_state_receipt
    assert result.batch.terminal_outcome.goal_receipt
    assert model.calls == 1
    before = counts(connection_factory)
    assert runner.run(viewer, ids).replayed
    assert model.calls == 1 and counts(connection_factory) == before


@pytest.mark.parametrize("lookup_scope", ["owner", "history"])
@pytest.mark.parametrize("interrupted", [False, True])
@pytest.mark.parametrize("direct_read", [False, True])
@pytest.mark.parametrize("many_reads", [False, True])
def test_native_issued_goal_basis_read_corrects_unknown_ref_and_completes_replay(
    connection_factory, tenant, lookup_scope, interrupted, direct_read, many_reads
):
    from fyralis.foundation import ObjectId
    from fyralis.semantic_loop import InlineSearchQuestions
    from tests.evidence.conftest import candidate
    from tests.retrieval.conftest import bind_objects

    first_text = (
        SOURCE
        + "\n\n"
        + ("The recovery engine keeps cancellation-safe checkpoints for its continuing work. " * 20)
    )
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (first_text,),
        write_capabilities=frozenset(
            {RunCapability.SEARCH, RunCapability.OBJECT_STATE, RunCapability.GOAL}
        ),
    )

    class Seed(AtomicProposalModel):
        def propose_atomic_joint_batch(self, *args, **kwargs):
            proposal = super().propose_atomic_joint_batch(*args, **kwargs)
            if many_reads:
                proposal["response"]["goal_updates"][0]["desired_state"] += " " + "milestone " * 350
            return proposal

    first = SharedIdentityBatchRunner(app, Seed(), CONFIG).run(viewer, ids)
    goal = first.batch.terminal_outcome.goal_receipt.versions[0]
    owner = app.objects.get(tenant, ObjectId(goal.owner_object_id), viewer)
    text = "Project Lantern status is being checked."
    later = app.evidence.append_for_identity(
        candidate(
            tenant, "decisions", "later-goal-source-read", "1", order=2, content=text
        ).model_copy(
            update={"attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)}
        ),
        "held:later-goal-source-read",
    ).evidence
    bind_objects(app.objects, later, (owner,), viewer)
    config = CONFIG.model_copy(update={"bootstrap_max_characters": 1024})

    class Reader:
        supports_identity_selectors = True
        supports_atomic_joint_submission = True
        supports_evidence_content_reads = True
        calls = 0

        def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
            self.calls += 1
            visible = current()
            if not visible.goal_lookup_results:
                if lookup_scope == "owner":
                    owner_handle = next(
                        o.handle
                        for o in visible.context.resolved_objects
                        if o.canonical_name == "Project Lantern"
                    )
                    query = {"owner": owner_handle.model_dump(mode="json")}
                else:
                    prior = next(g for g in visible.goals if g.desired_state == goal.desired_state)
                    query = {"goal": prior.handle.model_dump(mode="json")}
                if many_reads:
                    failed = {
                        "queries": [query, {"owner": {"kind": "object", "token": "h_unissued"}}]
                    }
                    with pytest.raises(ValueError):
                        kwargs["lookup_goals"](failed)
                    assert not current().goal_lookup_results
                lookup_result = kwargs["lookup_goals"](
                    {"queries": [{**query, "limit": i} for i in range(1, 21)]}
                    if many_reads
                    else query
                )
                if many_reads:
                    assert len(lookup_result["results"]) == 20
                    assert (
                        sum(
                            len(g["desired_state"])
                            for page in lookup_result["results"]
                            for g in (*page["goals"], *page["history"])
                        )
                        > 64000
                    )
                    lookup_result = lookup_result["results"][0]
                assert lookup_result["goals" if lookup_scope == "owner" else "history"]
                if interrupted:
                    raise RuntimeError("interrupt after durable Goal lookup")
                visible = current()
            assert len(visible.goal_lookup_results) == (20 if many_reads else 1)
            prior = next(g for g in visible.goals if g.desired_state == goal.desired_state)
            reference = prior.basis_evidence[0]
            assert reference not in visible.model_evidence_handles
            with pytest.raises(ValueError, match=r"issued.*Evidence|Evidence.*issued"):
                search(InlineSearchQuestions(questions=("evidence:h_ffffffffffffffffffffffff",)))
            if direct_read:
                with pytest.raises(ValueError, match="issued"):
                    kwargs["read_evidence_contents"](("h_unissued",))
                original = kwargs["read_evidence_contents"]((reference.token,))
                assert original == {reference.token: first_text}
                assert current().remaining_search_rounds == config.max_search_rounds
                return {
                    "identity_batch": None,
                    "response": {
                        "kind": "finalize",
                        "objects": [],
                        "open_investigations": [],
                        "investigation_decisions": [],
                        "goal_updates": [],
                    },
                }
            result = search(InlineSearchQuestions(questions=("evidence:" + reference.token,)))
            assert [e.handle for e in result.search.results.visible_evidence] == [reference]
            assert result.search.results.visible_evidence[0].content == first_text
            assert result.remaining_search_rounds == config.max_search_rounds - 1
            return {
                "identity_batch": None,
                "response": {
                    "kind": "finalize",
                    "objects": [],
                    "open_investigations": [],
                    "investigation_decisions": [],
                    "goal_updates": [],
                },
            }

    model = Reader()
    runner = SharedIdentityBatchRunner(app, model, config)
    if interrupted:
        with pytest.raises(RuntimeError, match="interrupt after durable Goal lookup"):
            runner.run(viewer, (later.evidence_id,))
    result = runner.run(viewer, (later.evidence_id,))
    assert result.acknowledged and result.batch.terminal_outcome.no_change
    with connection_factory() as c:
        receipt_counts = c.execute(
            "SELECT jsonb_array_length(goal_lookups) FROM semantic_runs.runs "
            "WHERE jsonb_array_length(goal_lookups)>0"
        ).fetchall()
    assert (20 if many_reads else 1,) in receipt_counts
    before = counts(connection_factory)
    assert runner.run(viewer, (later.evidence_id,)).replayed
    assert model.calls == (2 if interrupted else 1) and counts(connection_factory) == before
