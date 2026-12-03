import json
import subprocess
from pathlib import Path

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_transport import CodexCliProtocolError
from fyralis.semantic_loop import learning_compat
from fyralis.semantic_loop.errors import SemanticRunConflict
from fyralis.semantic_loop.learning import LearningRunIndeterminate
from fyralis.semantic_loop.learning_reference_repair import (
    LearningReferenceRepairOutput,
    LearningReferenceReplacement,
    apply_reference_repair,
    prepare_reference_repair,
    validate_repair_preserves_content,
)
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisRequest,
    batch_learning_hypothesis_requests,
    validate_learning_assessment_references,
)
from tests.support.semantic_loop_learning_reference_repair import restart
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime

FIXTURE = Path(__file__).parent / "fixtures/learning_reference_repair"


def saved_packet():
    request = LearningHypothesisRequest.model_validate_json((FIXTURE / "request.json").read_text())
    repair = prepare_reference_repair(request, (FIXTURE / "rejected.json").read_bytes())
    assert repair is not None and len(repair.issues) == 1
    return request.model_copy(update={"repair": repair})


def correct_patch(request):
    return LearningReferenceRepairOutput(
        replacements=tuple(
            LearningReferenceReplacement(
                path=i.path,
                replacement=next(r for r in i.issued_references if r == i.rejected_reference + "7"),
            )
            for i in request.repair.issues
        )
    )


def test_saved_live_typo_repairs_only_the_invalid_field_and_preserves_raw_response():
    request = saved_packet()
    result = apply_reference_repair(request.repair, correct_patch(request))
    validate_learning_assessment_references(request, result)
    assert (
        request.repair.rejected_response_json.encode() == (FIXTURE / "rejected.json").read_bytes()
    )
    before = json.loads(request.repair.rejected_response_json)
    assert result.proposal.text == before["proposal"]["text"]
    assert result.reason == before["reason"]
    assert result.assessment.cases[0].scope == before["assessment"]["cases"][0]["scope"]
    with pytest.raises(ValueError, match="frozen valid content"):
        validate_repair_preserves_content(
            request.repair, result.model_copy(update={"reason": "A changed claim."})
        )
    with pytest.raises(ValueError, match="exactly the invalid"):
        apply_reference_repair(request.repair, LearningReferenceRepairOutput(replacements=()))
    with pytest.raises(ValueError, match="unissued"):
        apply_reference_repair(
            request.repair,
            LearningReferenceRepairOutput(
                replacements=(
                    LearningReferenceReplacement(
                        path=request.repair.issues[0].path, replacement="guessed"
                    ),
                )
            ),
        )


def test_provider_uses_patch_only_schema_and_normal_validation():
    request = saved_packet()

    def runner(command, prompt, workspace, timeout):
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        assert set(schema["properties"]) == {"replacements"}
        assert "Repair only the issued invalid reference fields" in prompt
        Path(command[command.index("--output-last-message") + 1]).write_text(
            correct_patch(request).model_dump_json()
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    result = provider.test_learning_hypothesis(request)
    validate_learning_assessment_references(request, result)


class RepairModel(ScientificModel):
    def __init__(self, *, search=False, bad=None):
        super().__init__(write=True, search_first=search)
        self.bad = bad
        self.correct_reference = None

    def test_learning_hypothesis(self, request):
        if request.repair is not None:
            self.hypothesis_requests.append(request)
            patch = LearningReferenceRepairOutput(
                replacements=tuple(
                    LearningReferenceReplacement(path=i.path, replacement=self.correct_reference)
                    for i in request.repair.issues
                )
            )
            output = apply_reference_repair(request.repair, patch)
            if self.bad == "meaning":
                return output.model_copy(
                    update={"reason": "The claim was broadened during repair."}
                )
            if self.bad == "reference":
                return output.model_copy(
                    update={
                        "assessment": output.assessment.model_copy(
                            update={"related_entry_version_ids": ("another-unissued",)}
                        )
                    }
                )
            return output
        output = super().test_learning_hypothesis(request)
        if output.decision == "search":
            return output
        self.correct_reference = request.trajectories[0].entries[0].entry_version_id
        invalid = output.model_copy(
            update={
                "assessment": output.assessment.model_copy(
                    update={"related_entry_version_ids": ("unissued-state-reference",)}
                )
            }
        )
        raise CodexCliProtocolError(
            "unissued related State", diagnostic_response_bytes=invalid.model_dump_json().encode()
        )


@pytest.mark.parametrize("search", [False, True])
def test_automatic_repair_counts_calls_separately_from_search_and_writes_once(
    connection_factory, instant, evidence_ledger, object_registry, tenant, search
):
    model = RepairModel(search=search)
    loop, frontier_request, seed = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    frontier = learning_compat.run_frontier_once(loop, frontier_request)
    seed = seed.model_copy(update={"seed_id": frontier.seed_ids[0]})
    result = learning_compat.run_next_seed(loop, seed)
    assert result.disposition == "learned_belief"
    assert result.provider_calls == 2 + search
    assert result.search_count == int(search)
    replay = learning_compat.run_next_seed(restart(loop), seed)
    assert replay.replayed and len(model.hypothesis_requests) == 2 + search
    with connection_factory() as c:
        assert c.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
            "WHERE formation_mode='synthesized'"
        ).fetchone() == (1,)
        assert c.execute(
            "SELECT semantic_calls FROM semantic_runs.runs WHERE semantic_run_id=%s",
            (seed.seed_id,),
        ).fetchone() == (2 + search,)
        journal = c.execute(
            "SELECT repair_journal FROM semantic_runs.attempts WHERE semantic_run_id=%s "
            "AND repair_journal IS NOT NULL",
            (seed.seed_id,),
        ).fetchone()[0]
        assert journal["status"] == "completed"
        assert (
            "unissued-state-reference"
            in journal["request_json"]["repair"]["rejected_response_json"]
        )


class Crash(BaseException):
    pass


@pytest.mark.parametrize("boundary", ["pending", "acknowledged", "written"])
def test_restart_resumes_journal_without_repeating_completed_calls_or_writes(
    connection_factory, instant, evidence_ledger, object_registry, tenant, monkeypatch, boundary
):
    model = RepairModel()
    loop, frontier_request, seed = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    frontier = learning_compat.run_frontier_once(loop, frontier_request)
    seed = seed.model_copy(update={"seed_id": frontier.seed_ids[0]})
    method = {
        "pending": "_resume_hypothesis_repair",
        "acknowledged": "_apply_final_output",
        "written": "_complete_seed",
    }[boundary]

    def crash(*args, **kwargs):
        raise Crash()

    monkeypatch.setattr(loop, method, crash)
    with pytest.raises(Crash):
        learning_compat.run_next_seed(loop, seed)
    assert len(model.hypothesis_requests) == (1 if boundary == "pending" else 2)
    fresh = restart(loop)
    result = learning_compat.run_next_seed(fresh, seed)
    assert result.disposition == "learned_belief"
    assert result.provider_calls == 2
    assert learning_compat.run_next_seed(fresh, seed).replayed
    assert len(model.hypothesis_requests) == 2
    with connection_factory() as c:
        assert c.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
            "WHERE formation_mode='synthesized'"
        ).fetchone() == (1,)


@pytest.mark.parametrize("bad", ["meaning", "reference"])
def test_bad_repair_is_terminal_without_a_second_repair_or_state_write(
    connection_factory, instant, evidence_ledger, object_registry, tenant, bad
):
    model = RepairModel(bad=bad)
    loop, frontier_request, seed = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    frontier = learning_compat.run_frontier_once(loop, frontier_request)
    seed = seed.model_copy(update={"seed_id": frontier.seed_ids[0]})
    with pytest.raises(ValueError):
        learning_compat.run_next_seed(loop, seed)
    with pytest.raises(SemanticRunConflict, match="previously failed"):
        learning_compat.run_next_seed(restart(loop), seed)
    assert len(model.hypothesis_requests) == 2
    with connection_factory() as c:
        assert c.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
            "WHERE formation_mode='synthesized'"
        ).fetchone() == (0,)
        assert c.execute(
            "SELECT semantic_calls FROM semantic_runs.runs WHERE semantic_run_id=%s",
            (seed.seed_id,),
        ).fetchone() == (2,)


def test_inflight_repair_does_not_silently_repeat_an_unacknowledged_call(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    class InflightModel(RepairModel):
        def test_learning_hypothesis(self, request):
            if request.repair is not None:
                self.hypothesis_requests.append(request)
                raise Crash()
            return super().test_learning_hypothesis(request)

    model = InflightModel()
    loop, frontier_request, seed = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    frontier = learning_compat.run_frontier_once(loop, frontier_request)
    seed = seed.model_copy(update={"seed_id": frontier.seed_ids[0]})
    with pytest.raises(Crash):
        learning_compat.run_next_seed(loop, seed)
    with pytest.raises(LearningRunIndeterminate):
        learning_compat.run_next_seed(restart(loop), seed)
    assert len(model.hypothesis_requests) == 2


def test_invalid_schema_and_unsupported_meaning_do_not_become_reference_repairs():
    request = saved_packet().model_copy(update={"repair": None})
    assert prepare_reference_repair(request, b"{broken") is None
    repaired = apply_reference_repair(saved_packet().repair, correct_patch(saved_packet()))
    assessment = repaired.assessment.model_copy(
        update={
            "cases": (
                repaired.assessment.cases[0].model_copy(
                    update={
                        "observations": (
                            repaired.assessment.cases[0]
                            .observations[0]
                            .model_copy(update={"quote": "Invented fact."}),
                        )
                    }
                ),
                *repaired.assessment.cases[1:],
            )
        }
    )
    wrong = repaired.model_copy(update={"assessment": assessment})
    assert prepare_reference_repair(request, wrong.model_dump_json().encode()) is None
    with pytest.raises(ValueError, match="unsupported quote"):
        validate_learning_assessment_references(request, wrong)


def test_one_repair_allowance_is_shared_across_the_seed_search_rounds(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    class TwiceInvalid(RepairModel):
        def test_learning_hypothesis(self, request):
            if request.repair is not None:
                return super().test_learning_hypothesis(request)
            output = ScientificModel.test_learning_hypothesis(self, request)
            self.correct_reference = request.trajectories[0].entries[0].entry_version_id
            output = output.model_copy(
                update={
                    "assessment": output.assessment.model_copy(
                        update={"related_entry_version_ids": ("unissued-state-reference",)}
                    )
                }
            )
            if not request.search_rounds:
                output = output.model_copy(
                    update={
                        "decision": "search",
                        "proposal": None,
                        "search_questions": ("Which observed history contradicts the claim?",),
                    }
                )
            raise CodexCliProtocolError(
                "unissued", diagnostic_response_bytes=output.model_dump_json().encode()
            )

    model = TwiceInvalid()
    loop, frontier_request, seed = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    frontier = learning_compat.run_frontier_once(loop, frontier_request)
    seed = seed.model_copy(update={"seed_id": frontier.seed_ids[0]})
    with pytest.raises(CodexCliProtocolError):
        learning_compat.run_next_seed(loop, seed)
    assert len(model.hypothesis_requests) == 3
    assert sum(q.repair is not None for q in model.hypothesis_requests) == 1
    with connection_factory() as c:
        assert c.execute(
            "SELECT semantic_calls FROM semantic_runs.runs WHERE semantic_run_id=%s",
            (seed.seed_id,),
        ).fetchone() == (3,)
        assert c.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
            "WHERE formation_mode='synthesized'"
        ).fetchone() == (0,)


def test_legacy_batch_projection_cannot_silently_drop_repair_context():
    with pytest.raises(ValueError, match="single-seed transport"):
        batch_learning_hypothesis_requests((saved_packet(),))
