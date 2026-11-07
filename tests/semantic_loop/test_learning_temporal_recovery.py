"""Regressions from actual sequential temporal-coherence runs; no weakened belief gate."""

from pathlib import Path

import pytest

from fyralis.semantic_loop import learning_compat
from fyralis.semantic_loop.learning_reference_repair import (
    prepare_reference_repair,
)
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    validate_learning_assessment_references,
    validate_learning_basis,
)
from tests.support.semantic_loop_learning_reference_repair import restart
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime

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


def test_live_terminal_punctuation_resolves_to_exact_source_without_a_repair():
    request, raw, output = packet("quote")
    # The current resolver accepts source-equivalent terminal clause punctuation.
    # Keep the captured failed receipt unchanged; no new model call is necessary.
    validate_learning_assessment_references(request, output)
    assert prepare_reference_repair(request, raw) is None
    assert output.model_dump(mode="json")["proposal"] is not None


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
    frontier = learning_compat.run_frontier_once(loop, frontier_request)
    outcome = learning_compat.run_next_seed(loop, seed_request)
    assert outcome.disposition == "investigation" and len(outcome.investigation_ids) == 1
    calls = len(model.hypothesis_requests)
    replay = learning_compat.run_next_seed(
        restart(loop), seed_request.model_copy(update={"seed_id": frontier.seed_ids[0]})
    )
    assert replay.replayed and calls == len(model.hypothesis_requests)
    with connection_factory() as c:
        assert c.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
            "WHERE tenant_id=%s AND formation_mode='synthesized'",
            (str(tenant),),
        ).fetchone() == (0,)
