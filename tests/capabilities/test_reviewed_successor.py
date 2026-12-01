"""A reviewed successor must clear stale support without deleting its historical citation."""

from fyralis.app.capability_requests import CapabilityReviewCommand
from fyralis.foundation import RunId
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import (
    ObjectLocalStateFormationContext,
    RunCapability,
    RunMode,
    SemanticRunRequest,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from fyralis.semantic_loop.capabilities import (
    CapabilityChange,
    CapabilityGrounding,
    CapabilityPublication,
    CapabilityReference,
)
from fyralis.semantic_loop.capability_inquiries import CapabilityRequestAssessment
from fyralis.semantic_loop.capability_operations import CreateCapabilityRequest
from fyralis.semantic_loop.learning_assessment import LearningObservation
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryOutput,
    LearningHypothesisOutput,
    LearningSeedProposal,
)
from tests.capabilities.test_inquiry_loop import COMPANY
from tests.capabilities.test_operations_service import operations_env as operations_env
from tests.retrieval.conftest import bind_objects, commit_evidence
from tests.support.semantic_loop_native_learning_effect import capability_review


def revise_stock(e, predecessor, version):
    app, viewer, owner = e.app, e.origin, e.owner
    ev = commit_evidence(
        app.evidence,
        e.tenant,
        source="stock-review",
        item=str(version),
        content=COMPANY + f" Current stock review {version}; delivery is not verified.",
        attributes=(("native_signal_type", "local_session.transcript.content"),),
    )
    bind_objects(app.objects, ev, (owner,), viewer)
    run = RunId(f"stock-review:{version}")
    context = app.retrieval.bootstrap(
        e.tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=run,
            trigger_evidence_id=ev.evidence_id,
            object_ids=(owner.object_id,),
        ),
    )
    app.journal.begin_or_load(
        SemanticRunRequest(
            tenant_id=e.tenant,
            semantic_run_id=run,
            principal=viewer,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.OBJECT_STATE}),
            context=context,
        )
    )
    head = (
        app.object_states.load(e.tenant, viewer, context.snapshot, (owner.object_id,))
        .targets[0]
        .current
    )
    prior = next(x for x in head.active_entries if x.entry_version_id == predecessor)
    mutation = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="revise",
        entry_id=prior.entry_id,
        entry_version=version,
        entry_version_id=f"stock:{version}",
        dimension=prior.dimension,
        statement=ev.candidate.content,
        basis_evidence_ids=(ev.evidence_id,),
        grounded_object_ids=(owner.object_id,),
        predecessor_version_id=predecessor,
        close_disposition=None,
        close_reason=None,
    )
    effect = make_object_local_state_entry_effect(
        effect_ordinal=1,
        object_id=owner.object_id,
        expected_object_version=owner.object_version,
        expected_state_version=head.state_version,
        expected_prior_effect_digest=head.effect_digest,
        supporting_evidence_ids=(ev.evidence_id,),
        grounded_object_ids=(owner.object_id,),
        entry_mutations=(mutation,),
        active_entry_version_ids=tuple(
            sorted(
                (
                    *[x for x in head.active_entry_version_ids if x != predecessor],
                    mutation.entry_version_id,
                )
            )
        ),
        access_scope_digest=context.snapshot.access_scope_digest,
        formation_context=ObjectLocalStateFormationContext(
            turn_request_digest="1" * 64,
            model_evidence_ids=(ev.evidence_id,),
            trigger_evidence_ids=(ev.evidence_id,),
        ),
    )
    app.object_states.apply_effects(e.tenant, run, viewer, (effect,))
    return ev


def test_reviewed_successor_clears_staleness_then_new_revision_invalidates_again(
    operations_env,
    monkeypatch,
):
    e = operations_env
    original = CapabilityReference(capability_id=e.learning.record.capability_id, version=1)
    revise_stock(e, "stock:1", 2)
    assert e.app.capabilities.get(e.origin, original).needs_review

    def review(request, select, prepare, **kwargs):
        ids = select(
            LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis="Review historical dispatch mechanics against revised stock",
                        why_useful=(
                            "Keep history while explicitly accounting for the updated record."
                        ),
                        focus_object_ids=(e.owner.object_id,),
                        source_entry_version_ids=tuple(
                            x.entry_version_id for x in request.frontier_entries
                        ),
                    ),
                )
            )
        )
        q = prepare(ids[0])
        q.read_capabilities({})
        current = next(v.record for v in q.current().capability_context if v.record.version == 1)
        entries = {x.entry_version_id: x for t in q.current().trajectories for x in t.entries}
        refs = tuple(
            LearningObservation(entry_version_id=k, quote=entries[k].statement)
            for k in ["stock:1", "stock:2"]
        )
        q.explain(
            "Historical reported dispatch is retained; updated stock is explicitly reviewed. "
            "No execution or current promise is established."
        )
        reply = q.publish_capabilities(
            CapabilityPublication(
                command_id="review-successor",
                changes=(
                    CapabilityChange(
                        key="dispatch",
                        operation="revise",
                        capability_id=current.capability_id,
                        expected_version=1,
                        provider_object_id=e.owner.object_id,
                        definition=current.definition,
                        assessment=CapabilityGrounding(
                            basis="reported_action",
                            scope="Historical dispatch with revised stock reviewed",
                            observations=refs,
                            limits=("No current delivery promise",),
                        ),
                    ),
                ),
            ).model_dump(mode="json")
        )
        assert not reply["capabilities"][0]["needs_review"]
        ref = CapabilityReference(capability_id=current.capability_id, version=2)
        assert (
            q.submit(
                LearningHypothesisOutput(
                    decision="no_candidate",
                    reason="Explicit review only; no scientific generalization.",
                    capability_review=capability_review(q.current()),
                    request_assessment=CapabilityRequestAssessment(
                        capability=ref,
                        status="unknown",
                        summary="Actual allocation still needs a human.",
                        missing_conditions=("Actual allocation",),
                        observations=refs,
                    ),
                )
            )["status"]
            == "accepted"
        )

    monkeypatch.setattr(e.learning, "run_learning_pass_with_tools", review)
    r = e.app.capability_requests.create(
        e.origin, CreateCapabilityRequest(command_id="stock-request", terms=e.terms)
    ).request
    r = e.app.capability_requests.assess(
        e.planner,
        r.request_id,
        CapabilityReviewCommand(command_id="stock-review", expected_version=1),
    ).request
    ref = r.assessment.assessment.capability
    assert ref.version == 2 and not e.app.capabilities.get(e.origin, ref).needs_review
    assert e.app.capabilities.get(e.origin, original).needs_review
    cutoff = e.app.retrieval.freeze_snapshot(
        e.tenant, e.origin, RunId("review-cutoff")
    ).evidence_cutoff_sequence
    revise_stock(e, "stock:2", 3)
    assert e.app.capabilities.get(e.origin, ref).needs_review
    assert not e.app.capabilities.get(e.origin, ref, cutoff=cutoff).needs_review
