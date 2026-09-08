"""Regressions from actual sequential temporal-coherence runs; no weakened belief gate."""

from pathlib import Path

import pytest

from fyralis.semantic_loop.learning_reference_repair import (
    LearningReferenceRepairOutput,
    LearningReferenceReplacement,
    apply_reference_repair,
    prepare_reference_repair,
)
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    validate_learning_assessment_references,
    validate_learning_basis,
)
from tests.semantic_loop.test_learning_reference_repair import restart
from tests.semantic_loop.test_scientific_learning import ScientificModel, _runtime

FIXTURES = Path(__file__).parent / "fixtures/temporal_learning_recovery"


def packet(name):
    request = LearningHypothesisRequest.model_validate_json(
        (FIXTURES / f"{name}-request.json").read_text()
    )
    raw = (FIXTURES / f"{name}-response.json").read_bytes()
    return request, raw, LearningHypothesisOutput.model_validate_json(raw)


def test_pending_observations_ground_an_inquiry_without_supporting_its_hypothesis():
    request, _, output = packet("unresolved")
    assert all(not c.grounding and not c.counterexample for c in output.assessment.cases)
    validate_learning_assessment_references(request, output)
    basis = validate_learning_basis(request.trajectories, output)
    assert set(basis) == {
        r.entry_version_id for c in output.assessment.cases for r in c.observations
    }
    with pytest.raises(ValueError, match="observed assessment support"):
        validate_learning_basis(
            request.trajectories, output.model_copy(update={"decision": "learned_belief"})
        )
    empty = output.model_copy(
        update={"assessment": output.assessment.model_copy(update={"cases": ()})}
    )
    with pytest.raises(ValueError, match="observed assessment support"):
        validate_learning_basis(request.trajectories, empty)


def test_live_terminal_punctuation_error_has_only_an_exact_source_span_repair():
    request, raw, output = packet("quote")
    with pytest.raises(ValueError, match="unsupported quote"):
        validate_learning_assessment_references(request, output)
    repair = prepare_reference_repair(request, raw)
    assert repair is not None and len(repair.issues) == 3
    assert all(i.path.endswith("/quote") and len(i.issued_references) == 1 for i in repair.issues)
    patch = LearningReferenceRepairOutput(
        replacements=tuple(
            LearningReferenceReplacement(path=i.path, replacement=i.issued_references[0])
            for i in repair.issues
        )
    )
    recovered = apply_reference_repair(repair, patch)
    validate_learning_assessment_references(
        request.model_copy(update={"repair": repair}), recovered
    )
    assert recovered.proposal == output.proposal and recovered.reason == output.reason
    assert [c.grounding for c in recovered.assessment.cases] == [
        c.grounding for c in output.assessment.cases
    ]
    assert repair.rejected_response_json.encode() == raw


def test_unsupported_words_are_not_repaired_as_punctuation():
    request, _, output = packet("unresolved")
    case = output.assessment.cases[0]
    ref = case.observations[0].model_copy(update={"quote": "Approval was granted in 900 days."})
    bad = output.model_copy(
        update={
            "assessment": output.assessment.model_copy(
                update={"cases": (case.model_copy(update={"observations": (ref,)}),)}
            )
        }
    )
    assert prepare_reference_repair(request, bad.model_dump_json().encode()) is None
    with pytest.raises(ValueError, match="unsupported quote"):
        validate_learning_assessment_references(request, bad)


def test_pending_inquiry_persists_and_replays_without_synthesized_state(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
):
    class PendingModel(ScientificModel):
        def test_learning_hypothesis(self, request):
            output = super().test_learning_hypothesis(request)
            return output.model_copy(
                update={
                    "assessment": output.assessment.model_copy(
                        update={
                            "cases": tuple(
                                c.model_copy(
                                    update={
                                        "grounding": False,
                                        "falsification_test": False,
                                        "counterexample": False,
                                    }
                                )
                                for c in output.assessment.cases
                            )
                        }
                    )
                }
            )

    model = PendingModel(investigate=True)
    loop, frontier_request, seed_request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    frontier = loop.run_frontier_once(frontier_request)
    outcome = loop.run_next_seed(seed_request)
    assert outcome.disposition == "investigation" and len(outcome.investigation_ids) == 1
    calls = len(model.hypothesis_requests)
    replay = restart(loop).run_next_seed(
        seed_request.model_copy(update={"seed_id": frontier.seed_ids[0]})
    )
    assert replay.replayed and calls == len(model.hypothesis_requests)
    with connection_factory() as c:
        assert c.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
            "WHERE tenant_id=%s AND formation_mode='synthesized'",
            (str(tenant),),
        ).fetchone() == (0,)
