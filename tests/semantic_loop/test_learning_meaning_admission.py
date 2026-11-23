"""Versioned admission/writer boundaries for claim-relative observed support."""

import pytest

from fyralis.foundation import EvidenceId, ObjectId, RunId
from fyralis.semantic_loop import learning_compat
from fyralis.semantic_loop.learning import (
    ActiveSynthesizedEntry,
    LearningModelOutput,
    LearningModelRequest,
    LearningStateEntryVersion,
    LearningTrajectory,
    ShadowLearningContext,
    ShadowLearningProposal,
    ShadowLearningReceipt,
    _admit_learning_output,
    assess_shadow_learning_candidate,
    make_shadow_learning_state_mutation,
)
from tests.support.semantic_loop_learning_assessment import assessment, case


def admission(*, close=False):
    text = "First release waited two days. Second release was approved immediately."
    target = ActiveSynthesizedEntry(
        owner_object_id=ObjectId("customer"),
        entry_version_id="prior",
        dimension="review duration",
        statement="Every release waits two days.",
    )
    meaning = assessment(
        [case(quote="Second release was approved immediately.", counterexample=True)]
        if close
        else [case(), case(quote="Second release was approved immediately.")],
        claim_change="retired" if close else "new",
    )
    request = LearningModelRequest(
        learning_run_id=RunId("meaning-write"),
        trajectories=(
            LearningTrajectory(
                trajectory_id="history",
                episode_id="object:customer",
                access_scope_digest="0" * 64,
                entries=(
                    LearningStateEntryVersion(
                        object_id=ObjectId("customer"),
                        state_version=1,
                        state_effect_digest="1" * 64,
                        entry_version_id="entry-1",
                        statement=text,
                    ),
                ),
            ),
        ),
        eligible_owner_ids_nearest_first=(ObjectId("vendor"), ObjectId("customer")),
        active_synthesized_entries=(target,) if close else (),
    )
    from fyralis.semantic_loop.object_states import ObjectLocalStateCloseDisposition

    output = LearningModelOutput(
        assessment=meaning,
        decision="transition",
        operation="close" if close else "add",
        dimension="review duration",
        statement=target.statement
        if close
        else "The two observed releases waited two days and zero days respectively.",
        owner_object_id=ObjectId("customer"),
        target_entry_version_id="prior" if close else None,
        basis_trajectory_ids=("history",),
        basis_entry_version_ids=("entry-1",),
        counterexample_trajectory_ids=("history",) if close else (),
        close_disposition=ObjectLocalStateCloseDisposition.RETRACTED if close else None,
        close_reason="One zero-day outcome falsifies every release." if close else None,
        reason="A bounded observed comparison.",
    )
    return _admit_learning_output(request, output, falsification_test_trajectory_ids=("history",))


@pytest.mark.parametrize("close", [False, True])
def test_claim_receipt_roundtrip_preserves_cases_and_one_state_basis(close):
    context, proposal, receipt = admission(close=close)
    assert receipt.disposition == "candidate"
    assert receipt.assessed_grounding_case_count == (1 if close else 2)
    assert receipt.natural_owner_id == "customer"
    assert receipt.basis_entry_version_ids == ("entry-1",)
    assert "independent_episode_count" not in receipt.model_dump(mode="json")
    replay_context = ShadowLearningContext.model_validate_json(context.model_dump_json())
    replay_proposal = ShadowLearningProposal.model_validate_json(proposal.model_dump_json())
    replay_receipt = ShadowLearningReceipt.model_validate_json(receipt.model_dump_json())
    assert assess_shadow_learning_candidate(replay_context, replay_proposal) == replay_receipt


def test_receipt_rejects_changed_quote_owner_and_lifecycle_dimension():
    context, proposal, _ = admission()
    assert (
        "learning_assessed_owner_changed"
        in assess_shadow_learning_candidate(
            context, proposal.model_copy(update={"owner_object_id": ObjectId("vendor")})
        ).rejection_reasons
    )
    changed = context.assessment.model_copy(
        update={
            "cases": (
                case(quote="Invented approval time."),
                case(quote="Second release was approved immediately."),
            )
        }
    )
    assert (
        "observation_quote_not_supported"
        in assess_shadow_learning_candidate(
            context.model_copy(update={"assessment": changed}), proposal
        ).rejection_reasons
    )
    context, proposal, _ = admission(close=True)
    assert (
        "learning_lifecycle_dimension_changed"
        in assess_shadow_learning_candidate(
            context, proposal.model_copy(update={"dimension": "new subject"})
        ).rejection_reasons
    )


def test_writer_cannot_use_retirement_assessment_to_revise_positive_claim():
    context, proposal, receipt = admission(close=True)
    with pytest.raises(ValueError, match="assessed operation"):
        make_shadow_learning_state_mutation(
            context=context,
            proposal=proposal,
            receipt=receipt,
            owner_object_id=ObjectId("customer"),
            operation_ordinal=1,
            operation="revise",
            dimension=proposal.dimension,
            entry_id="prior-entry",
            entry_version=2,
            entry_version_id="prior-v2",
            statement=proposal.statement,
            basis_evidence_ids=(EvidenceId("evidence"),),
            grounded_object_ids=(ObjectId("customer"),),
            predecessor_version_id="prior",
            close_disposition=None,
            close_reason=None,
        )


def test_one_state_basis_survives_database_write_restart_and_access_filter(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    from fyralis.foundation import FrozenClock
    from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
    from fyralis.semantic_loop import (
        PostgresInvestigationStore,
        PostgresObjectLocalStateStore,
        PostgresRunJournal,
        RunCapability,
        RunMode,
        SemanticRunRequest,
    )
    from fyralis.semantic_loop.learning import PostgresLearningStateWriter
    from fyralis.semantic_loop.object_states import (
        ObjectLocalStateFormationContext,
        make_object_local_state_entry_effect,
        make_object_local_state_entry_mutation,
    )
    from fyralis.semantic_loop.scientific_learning import (
        LearningDiscoveryOutput,
        LearningHypothesisOutput,
        LearningProposal,
        LearningSeedProposal,
        PostgresScientificLearningLoop,
        ScientificLearningFrontierRequest,
        ScientificLearningSeedRequest,
    )
    from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object

    viewer = principal(tenant, "leadership")
    customer = register_object(object_registry, tenant, "Customer Rill", "meaning-customer")
    statement = (
        "Customer Rill: First release waited two days. Second release was approved immediately."
    )
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="meaning-observations",
        item="reviews",
        content=statement,
        compartments=frozenset({"leadership"}),
    )
    bind_objects(object_registry, evidence, (customer,), viewer)
    run_id = RunId("meaning-observed-state")
    context = PostgresRetrieval(connection_factory).bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=run_id,
            trigger_evidence_id=evidence.evidence_id,
        ),
    )
    clock = FrozenClock(instant)
    PostgresRunJournal(connection_factory, clock=clock).begin_or_load(
        SemanticRunRequest(
            tenant_id=tenant,
            semantic_run_id=run_id,
            principal=viewer,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.OBJECT_STATE}),
            context=context,
        )
    )
    store = PostgresObjectLocalStateStore(connection_factory, clock=clock)
    mutation = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="add",
        dimension="two release reviews",
        entry_id="reviews",
        entry_version=1,
        entry_version_id="entry-1",
        statement=statement,
        basis_evidence_ids=(evidence.evidence_id,),
        grounded_object_ids=(customer.object_id,),
        predecessor_version_id=None,
        close_disposition=None,
        close_reason=None,
    )
    effect = make_object_local_state_entry_effect(
        effect_ordinal=1,
        object_id=customer.object_id,
        expected_object_version=customer.object_version,
        expected_state_version=0,
        expected_prior_effect_digest=None,
        supporting_evidence_ids=(evidence.evidence_id,),
        grounded_object_ids=(customer.object_id,),
        entry_mutations=(mutation,),
        active_entry_version_ids=("entry-1",),
        access_scope_digest=context.snapshot.access_scope_digest,
        formation_context=ObjectLocalStateFormationContext(
            turn_request_digest="0" * 64,
            model_evidence_ids=(evidence.evidence_id,),
            trigger_evidence_ids=(evidence.evidence_id,),
        ),
    )
    store.apply_effects(tenant, run_id, viewer, (effect,))

    class Model:
        calls = 0

        def discover_learning(self, request):
            self.calls += 1
            return LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis="How do the two release review outcomes compare?",
                        why_useful="Preserve a bounded comparison.",
                        focus_object_ids=(customer.object_id,),
                        source_entry_version_ids=("entry-1",),
                    ),
                )
            )

        def test_learning_hypothesis(self, request):
            self.calls += 1
            assert len(request.trajectories) == 1
            assert request.trajectories[0].entries[0].source_lineage_ids == (
                str(evidence.evidence_id),
            )
            return LearningHypothesisOutput(
                decision="learned_belief",
                reason="The second recorded review was faster.",
                assessment=assessment(
                    [case(), case(quote="Second release was approved immediately.")],
                    owner_object_id=customer.object_id,
                ),
                proposal=LearningProposal(
                    text=(
                        "Among the two recorded releases, the second review was faster: "
                        "zero days versus two."
                    ),
                    dimension="review outcome comparison",
                ),
            )

    model = Model()

    def loop():
        return PostgresScientificLearningLoop(
            connection_factory,
            model,
            store,
            PostgresLearningStateWriter(connection_factory, store, clock=clock),
            PostgresInvestigationStore(connection_factory, clock=clock),
            clock=clock,
        )

    runtime = loop()
    frontier = learning_compat.run_frontier_once(
        runtime,
        ScientificLearningFrontierRequest(
            tenant_id=tenant,
            learning_run_id=RunId("meaning-frontier"),
            learning_scope="company",
            principal=viewer,
        ),
    )
    request = ScientificLearningSeedRequest(
        tenant_id=tenant,
        learning_scope="company",
        principal=viewer,
        snapshot=context.snapshot,
        seed_id=frontier.seed_ids[0],
    )
    outcome = learning_compat.run_next_seed(runtime, request)
    assert outcome.disposition == "learned_belief"
    assert outcome.admission_receipt.basis_entry_version_ids == ("entry-1",)
    assert outcome.admission_receipt.assessed_grounding_case_count == 2
    calls = model.calls
    replay = learning_compat.run_next_seed(loop(), request)
    assert replay.replayed and model.calls == calls
    version = outcome.state_write.object_state_receipt.updates[0].state_version
    readback = store.load_version(tenant, viewer, customer.object_id, version)
    learned = next(
        entry for entry in readback.active_entries if entry.formation_mode == "synthesized"
    )
    assert learned.basis_state_entry_version_ids == ("entry-1",)
    assert store.load_version(tenant, principal(tenant), customer.object_id, version) is None
