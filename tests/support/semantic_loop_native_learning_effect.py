"""Model-native effect producers for provider-free Learning scenarios."""

from fyralis.semantic_loop.capabilities import CapabilityReview
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisOutput,
    LearningHypothesisRequest,
)


def capability_review(context: LearningHypothesisRequest) -> CapabilityReview:
    """Explicit scripted judgment for native fixtures, never a runtime inference."""
    from fyralis.semantic_loop.learning_assessment import LearningObservation

    entry = context.trajectories[0].entries[0]
    return CapabilityReview(
        disposition="published" if context.capability_writes else "not_supported",
        reason="Authored scenario checks its specified research effect; capability publication "
        "is checked separately where authored, not inferred by this fixture.",
        observations=(
            LearningObservation(entry_version_id=entry.entry_version_id, quote=entry.statement),
        ),
    )


def native_effect(
    output: LearningHypothesisOutput, context: LearningHypothesisRequest
) -> dict[str, object]:
    effect: dict[str, object] = {"decision": output.decision, "reason": output.reason}
    # Current native finalization binds an acknowledged publication receipt itself.
    # The model supplies retained/not_supported only when no write already settled it.
    if context.capability_review_required and not context.capability_writes:
        effect["capability_review"] = (
            output.capability_review or capability_review(context)
        ).model_dump(mode="json")
    if output.decision == "no_candidate":
        return effect
    assert output.assessment is not None
    if output.decision == "learned_belief":
        assessment = output.assessment.model_dump(mode="json")
        assessment.pop("contribution_explanation")
        assert output.proposal is not None
        proposal = output.proposal.model_dump(mode="json", include={"text", "capability"})
        if context.target_entry_version_id is None:
            assessment.pop("claim_change")
            proposal["dimension"] = output.proposal.dimension
        else:
            assessment.pop("owner_object_id")
            assessment.pop("owner_reason")
        effect.update(assessment=assessment, proposal=proposal)
        return effect
    effect["observations"] = [
        observation.model_dump(mode="json")
        for case in output.assessment.cases
        for observation in case.observations
    ]
    if output.decision == "investigation":
        assert output.proposal is not None
        effect.update(
            next_needed=output.proposal.resolution_test,
            related_entry_version_ids=list(output.assessment.related_entry_version_ids),
        )
        if context.investigation is None:
            if output.proposal.reuse_investigation_id is not None:
                effect["reuse_investigation_id"] = output.proposal.reuse_investigation_id
            elif output.proposal.novelty_reason is not None:
                effect["novelty_reason"] = output.proposal.novelty_reason
    return effect
