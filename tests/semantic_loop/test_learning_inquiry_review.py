"""A lexical lookup match must not strand a distinct, grounded Learning inquiry."""

import json
import subprocess
from pathlib import Path

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import learning_compat
from fyralis.semantic_loop.inquiry_lookup import (
    InvestigationLookupItem,
    rank_open_inquiries,
    review_inquiry_opening,
)
from fyralis.semantic_loop.learning_inquiry_review import (
    LearningInquiryReviewRepair,
    validate_inquiry_review_repair,
)
from fyralis.semantic_loop.scientific_learning import LearningHypothesisOutput
from tests.support.semantic_loop_learning_reference_repair import restart
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime

FIXTURE = Path(__file__).parent / "fixtures/learning_inquiry_review"


def corrected(repair):
    output = LearningHypothesisOutput.model_validate_json(repair.rejected_response_json)
    return output.model_copy(
        update={
            "proposal": output.proposal.model_copy(
                update={
                    "reviewed_investigation_ids": tuple(
                        c.investigation_id for c in repair.candidates
                    ),
                    "novelty_reason": output.proposal.novelty_reason
                    or "The new question requires distinct deployment log observations.",
                }
            )
        }
    )


@pytest.mark.parametrize("call", [10, 13, 21])
def test_recorded_distinct_questions_need_only_review_acknowledgement(call):
    packet = json.loads((FIXTURE / f"call-{call}.json").read_text())
    original = LearningHypothesisOutput.model_validate_json(json.dumps(packet["output"]))
    candidate = InvestigationLookupItem.model_validate_json(json.dumps(packet["candidate"]))
    matches = rank_open_inquiries(
        (candidate,), packet["question"], original.proposal.resolution_test, ()
    )
    assert matches == (candidate,)
    with pytest.raises(ValueError, match="reviewing"):
        review_inquiry_opening(
            matches,
            reviewed_ids=(),
            novelty_reason=original.proposal.novelty_reason,
            reuse_id=None,
            access_compartments=(),
        )
    repair = LearningInquiryReviewRepair(
        rejected_response_json=original.model_dump_json(),
        candidates=matches,
        access_compartments=(),
    )
    output = corrected(repair)
    validate_inquiry_review_repair(repair, output)
    assert output.assessment == original.assessment
    assert output.proposal.text == original.proposal.text
    assert output.proposal.resolution_test == original.proposal.resolution_test
    assert output.proposal.reuse_investigation_id is None
    for changed in (
        output.model_copy(update={"reason": "An invented new explanation."}),
        output.model_copy(
            update={"proposal": output.proposal.model_copy(update={"text": "A new question?"})}
        ),
        output.model_copy(
            update={"assessment": output.assessment.model_copy(update={"cases": ()})}
        ),
    ):
        with pytest.raises(ValueError, match="frozen meaning"):
            validate_inquiry_review_repair(repair, changed)
    with pytest.raises(ValueError, match="same access"):
        validate_inquiry_review_repair(
            repair,
            output.model_copy(
                update={
                    "proposal": output.proposal.model_copy(
                        update={"reuse_investigation_id": "forged"}
                    )
                }
            ),
        )
    restricted = repair.model_copy(
        update={"candidates": (candidate.model_copy(update={"access_compartments": ("private",)}),)}
    )
    with pytest.raises(ValueError, match="same access"):
        validate_inquiry_review_repair(
            restricted,
            output.model_copy(
                update={
                    "proposal": output.proposal.model_copy(
                        update={"reuse_investigation_id": candidate.investigation_id}
                    )
                }
            ),
        )


class ReviewModel(ScientificModel):
    def __init__(self, *, invalid=False):
        super().__init__(investigate=True)
        self.seed_count = 2
        self.invalid = invalid

    def discover_learning(self, request):
        result = super().discover_learning(request)
        return result.model_copy(
            update={
                "seeds": (
                    result.seeds[0],
                    result.seeds[1].model_copy(
                        update={"hypothesis": "Do deployment logs explain readiness waits?"}
                    ),
                )
            }
        )

    def test_learning_hypothesis(self, request):
        if isinstance(request.repair, LearningInquiryReviewRepair):
            self.hypothesis_requests.append(request)
            result = corrected(request.repair)
            # Delivery coverage is host-owned even in the durable standalone repair path.
            result = result.model_copy(
                update={
                    "proposal": result.proposal.model_copy(
                        update={"reviewed_investigation_ids": ()}
                    )
                }
            )
            if self.invalid:
                return result.model_copy(update={"reason": "A changed explanation."})
            return result
        output = super().test_learning_hypothesis(request)
        return output.model_copy(
            update={
                "proposal": output.proposal.model_copy(
                    update={
                        "text": request.hypothesis,
                        "novelty_reason": "Logs and ownership require distinct observations.",
                    }
                )
            }
        )


@pytest.mark.parametrize("crash_boundary", [None, "pending", "acknowledged"])
def test_distinct_inquiry_is_corrected_once_persisted_and_replayed(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
    monkeypatch,
    crash_boundary,
):
    model = ReviewModel()
    loop, frontier, seed = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    batch = learning_compat.run_frontier_once(loop, frontier)
    first = learning_compat.run_next_seed(
        loop, seed.model_copy(update={"seed_id": batch.seed_ids[0]})
    )
    target = seed.model_copy(update={"seed_id": batch.seed_ids[1]})

    class Crash(BaseException):
        pass

    if crash_boundary:
        method = (
            "_resume_hypothesis_repair" if crash_boundary == "pending" else "_apply_final_output"
        )

        def crash(*args, **kwargs):
            raise Crash()

        monkeypatch.setattr(loop, method, crash)
        with pytest.raises(Crash):
            learning_compat.run_next_seed(loop, target)
        loop = restart(loop)
    second = learning_compat.run_next_seed(loop, target)
    assert second.disposition == "investigation" and second.provider_calls == 2
    assert second.investigation_ids != first.investigation_ids
    assert len(model.hypothesis_requests) == 3
    repaired_request = model.hypothesis_requests[-1]
    assert isinstance(repaired_request.repair, LearningInquiryReviewRepair)
    assert learning_compat.run_next_seed(restart(loop), target).replayed
    assert len(model.hypothesis_requests) == 3
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM semantic_runs.investigations").fetchone() == (2,)
        row = c.execute(
            "SELECT repair_journal FROM semantic_runs.attempts WHERE semantic_run_id=%s",
            (target.seed_id,),
        ).fetchone()[0]
        assert row["status"] == "completed"
        assert row["request_json"]["repair"]["code"] == "inquiry_review_required"

    # The ordinary full-response provider path must carry this new repair without another wire API.
    expected = corrected(repaired_request.repair)

    def runner(command, prompt, workspace, timeout):
        assert "exact authorized lookup result" in prompt
        assert "Unrelated candidates need no disposition" not in prompt
        Path(command[command.index("--output-last-message") + 1]).write_text(
            expected.model_dump_json()
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    assert (
        CodexCliProvider(CodexCliConfig(), runner=runner).test_learning_hypothesis(repaired_request)
        == expected
    )


def test_invalid_review_correction_fails_without_publishing_or_repair_loop(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    model = ReviewModel(invalid=True)
    loop, frontier, seed = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    batch = learning_compat.run_frontier_once(loop, frontier)
    learning_compat.run_next_seed(loop, seed.model_copy(update={"seed_id": batch.seed_ids[0]}))
    target = seed.model_copy(update={"seed_id": batch.seed_ids[1]})
    with pytest.raises(ValueError, match="frozen meaning"):
        learning_compat.run_next_seed(loop, target)
    assert len(model.hypothesis_requests) == 3
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM semantic_runs.investigations").fetchone() == (1,)
        assert c.execute(
            "SELECT status, response_json FROM semantic_runs.attempts WHERE semantic_run_id=%s",
            (target.seed_id,),
        ).fetchone() == ("failed", None)
