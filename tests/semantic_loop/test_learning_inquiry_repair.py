"""Gap observations can support inquiry without becoming establishing evidence."""

import json
import subprocess
from pathlib import Path

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import learning_compat
from fyralis.semantic_loop.learning_inquiry_repair import LearningInquiryBasisRepair
from fyralis.semantic_loop.scientific_learning import validate_learning_assessment_references
from tests.support.semantic_loop_learning_reference_repair import restart
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


class GapModel(ScientificModel):
    def __init__(self):
        super().__init__(investigate=True)

    def test_learning_hypothesis(self, request):
        output = super().test_learning_hypothesis(request)
        cases = tuple(
            c.model_copy(
                update={
                    "grounding": False,
                    "falsification_test": False,
                    "counterexample": False,
                }
            )
            for c in output.assessment.cases
        )
        if request.repair is None:
            cases = ()
        else:
            assert isinstance(request.repair, LearningInquiryBasisRepair)
            assert json.loads(request.repair.rejected_response_json)["assessment"]["cases"] == []
        return output.model_copy(
            update={"assessment": output.assessment.model_copy(update={"cases": cases})}
        )


def test_missing_basis_gets_one_informed_repair_and_replays_without_calls(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    model = GapModel()
    loop, frontier_request, seed = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    frontier = learning_compat.run_frontier_once(loop, frontier_request)
    seed = seed.model_copy(update={"seed_id": frontier.seed_ids[0]})
    result = learning_compat.run_next_seed(loop, seed)
    assert result.disposition == "investigation"
    assert result.provider_calls == 2
    assert learning_compat.run_next_seed(restart(loop), seed).replayed
    assert len(model.hypothesis_requests) == 2
    request = model.hypothesis_requests[-1]
    output = model.test_learning_hypothesis(request)
    with pytest.raises(ValueError, match="cannot promote"):
        validate_learning_assessment_references(
            request, output.model_copy(update={"decision": "learned_belief"})
        )
    with connection_factory() as c:
        assert c.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
            "WHERE formation_mode='synthesized'"
        ).fetchone() == (0,)

    def runner(command, prompt, workspace, timeout):
        assert "preceding investigation response was rejected" in prompt
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        assert "decision" in schema["properties"] and "replacements" not in schema["properties"]
        Path(command[command.index("--output-last-message") + 1]).write_text(
            output.model_dump_json()
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    repaired = CodexCliProvider(CodexCliConfig(), runner=runner).test_learning_hypothesis(request)
    validate_learning_assessment_references(request, repaired)


@pytest.mark.parametrize("physical_call", [22, 23])
def test_recorded_rook_gap_is_an_inquiry_basis_and_not_a_comparative_conclusion(physical_call):
    from fyralis.semantic_loop.learning_assessment import (
        LearningAssessedCase,
        LearningObservation,
        assess_learning_meaning,
    )
    from fyralis.semantic_loop.learning_inquiry_repair import prepare_inquiry_basis_repair
    from fyralis.semantic_loop.scientific_learning import (
        LearningHypothesisOutput,
        LearningHypothesisRequest,
        validate_learning_basis,
    )

    fixture = Path(__file__).parent / "fixtures/rook_inquiry_basis"
    request = LearningHypothesisRequest.model_validate_json(
        (fixture / f"request-{physical_call}.json").read_text()
    )
    raw = (fixture / f"rejected-{physical_call}.json").read_bytes()
    rejected = LearningHypothesisOutput.model_validate_json(raw)
    with pytest.raises(ValueError, match="requires observed assessment support"):
        validate_learning_basis(request.trajectories, rejected)
    repair = prepare_inquiry_basis_repair(request, raw)
    assert repair is not None
    entry = next(
        e for h in request.trajectories for e in h.entries if "collector input" in e.statement
    )
    case = LearningAssessedCase(
        scope="A capture with a reported collector-input gap and no completed comparison result.",
        observations=(
            LearningObservation(entry_version_id=entry.entry_version_id, quote=entry.statement),
        ),
        grounding=False,
        falsification_test=False,
        counterexample=False,
    )
    assessment = rejected.assessment.model_copy(update={"cases": (case,)})
    inquiry = rejected.model_copy(update={"assessment": assessment})
    validate_learning_assessment_references(request.model_copy(update={"repair": repair}), inquiry)
    assert validate_learning_basis(request.trajectories, inquiry) == (entry.entry_version_id,)
    conclusion = assess_learning_meaning(
        assessment,
        observed_statements={entry.entry_version_id: entry.statement},
        related_entry_ids=frozenset(
            e.entry_version_id for h in request.trajectories for e in h.entries
        ),
        owner_ids=frozenset(o.object_id for o in request.owner_candidates),
        operation="add",
    )
    assert conclusion.assessed_grounding_case_count == 0
    assert "insufficient_assessed_grounding_cases" in conclusion.rejection_reasons
