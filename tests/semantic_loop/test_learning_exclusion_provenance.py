"""Cited limits remain traceable without acquiring corroborating force."""

import pytest

from fyralis.semantic_loop import learning_compat
from fyralis.semantic_loop.learning import (
    LearningModelOutput,
    LearningModelRequest,
    ShadowLearningContext,
    _admit_learning_output,
    assess_shadow_learning_candidate,
)
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisOutput,
    LearningProposal,
    validate_learning_basis,
)
from tests.support.semantic_loop_claim_support_repair import _cases
from tests.support.semantic_loop_learning_assessment import assessment, case, check


def packet():
    trajectories = _cases()
    cases = [case(entry=f"{i}-duration", quote="duration fact.") for i in range(2)]
    cases.append(
        case(entry="2-duration", quote="duration fact.", grounding=False, falsification_test=False)
    )
    value = assessment(cases, owner_object_id=trajectories[0].entries[0].object_id)
    value = value.model_copy(update={"related_entry_version_ids": ("2-unrelated-deployment",)})
    output = LearningHypothesisOutput(
        decision="learned_belief",
        assessment=value,
        proposal=LearningProposal(
            dimension="comparison", text="Comparison with an explicit exclusion."
        ),
        reason="Two positive cases and one excluded case.",
    )
    return trajectories, output


def test_exclusion_citation_enters_current_admission_but_unquoted_context_does_not():
    histories, output = packet()
    basis = validate_learning_basis(histories, output)
    assert basis == ("0-duration", "1-duration", "2-duration")
    request = LearningModelRequest(
        learning_run_id="test",
        trajectories=histories,
        eligible_owner_ids_nearest_first=(histories[0].entries[0].object_id,),
    )
    proposed = LearningModelOutput(
        decision="transition",
        operation="add",
        dimension=output.proposal.dimension,
        statement=output.proposal.text,
        owner_object_id=output.assessment.owner_object_id,
        assessment=output.assessment,
        # Standalone adapters may still echo only establishing IDs; shared admission
        # derives complete provenance from the assessment instead of that duplicated list.
        basis_trajectory_ids=("case-0", "case-1"),
        basis_entry_version_ids=("0-duration", "1-duration"),
        reason=output.reason,
    )
    context, proposal, receipt = _admit_learning_output(request, proposed)
    assert context.assessment_provenance == "all_assessed"
    assert receipt.shadow_learning_version == "shadow-learning-v5"
    assert receipt.disposition == "candidate"
    assert receipt.assessed_grounding_case_count == 2
    assert receipt.basis_entry_version_ids == basis
    assert "2-unrelated-deployment" not in basis
    # Archived v4 JSON had no marker. Preserve its bytes/digest interpretation and basis.
    old_json = context.model_dump_json(exclude={"assessment_provenance"})
    old_context = ShadowLearningContext.model_validate_json(old_json)
    assert old_context.model_dump_json() == old_json
    old_proposal = proposal.model_copy(
        update={
            "basis_entry_version_ids": ("0-duration", "1-duration"),
            "basis_trajectory_ids": ("case-0", "case-1"),
        }
    )
    old_receipt = assess_shadow_learning_candidate(old_context, old_proposal)
    assert old_receipt.shadow_learning_version == "shadow-learning-v4"
    assert old_receipt.disposition == "candidate"
    assert (
        assess_shadow_learning_candidate(
            ShadowLearningContext.model_validate_json(old_json), old_proposal
        ).model_dump_json()
        == old_receipt.model_dump_json()
    )
    assert old_receipt.context_digest != receipt.context_digest


def test_only_exclusions_cannot_authorize_a_belief_or_retirement():
    histories, output = packet()
    cases = tuple(c.model_copy(update={"grounding": False}) for c in output.assessment.cases)
    output = output.model_copy(
        update={"assessment": output.assessment.model_copy(update={"cases": cases})}
    )
    with pytest.raises(ValueError, match="observed assessment support"):
        validate_learning_basis(histories, output)
    value = assessment([case(grounding=False)], claim_change="retired", owner_object_id=None)
    result = check(
        value,
        operation="close",
        target_entry_version_id="prior",
        target_owner_id=histories[0].entries[0].object_id,
    )
    assert "learning_assessment_requires_observed_basis" in result.rejection_reasons
    assert result.assessed_grounding_case_count == 0


def test_cited_exclusion_reaches_persisted_state_evidence_and_replay(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
):
    from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime

    class ExclusionModel(ScientificModel):
        def test_learning_hypothesis(self, request):
            output = super().test_learning_hypothesis(request)
            selected = {r.entry_version_id for c in output.assessment.cases for r in c.observations}
            excluded = next(
                e
                for h in request.trajectories
                for e in h.entries
                if e.entry_version_id not in selected
            )
            self.excluded = excluded.entry_version_id
            exclusion = case(
                entry=self.excluded,
                quote=excluded.statement,
                grounding=False,
                falsification_test=False,
            )
            return output.model_copy(
                update={
                    "assessment": output.assessment.model_copy(
                        update={"cases": (*output.assessment.cases, exclusion)}
                    )
                }
            )

    model = ExclusionModel(write=True)
    loop, frontier, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    selected = learning_compat.run_frontier_once(loop, frontier)
    outcome = learning_compat.run_next_seed(loop, request)
    assert outcome.disposition == "learned_belief"
    assert outcome.admission_receipt.assessed_grounding_case_count == 2
    with connection_factory() as connection:
        basis, evidence = connection.execute(
            """SELECT basis_state_entry_version_ids,
            basis_evidence_ids FROM semantic_runs.object_local_state_entry_versions
            WHERE tenant_id=%s AND formation_mode='synthesized' """,
            (str(tenant),),
        ).fetchone()
        excluded_evidence = connection.execute(
            """SELECT basis_evidence_ids
            FROM semantic_runs.object_local_state_entry_versions WHERE entry_version_id=%s""",
            (model.excluded,),
        ).fetchone()[0]
    assert model.excluded in basis
    assert set(excluded_evidence) <= set(evidence)
    calls = len(model.hypothesis_requests)
    replay = learning_compat.run_next_seed(
        loop, request.model_copy(update={"seed_id": selected.seed_ids[0]})
    )
    assert replay.replayed and len(model.hypothesis_requests) == calls
