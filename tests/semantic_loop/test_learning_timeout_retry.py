"""Settled timeout recovery preserves physical attempts and frozen logical rounds."""

import pytest

from fyralis.providers.codex_transport import CodexCliProtocolError, CodexCliTimeout
from fyralis.semantic_loop import learning_compat
from fyralis.semantic_loop.errors import SemanticRunConflict
from fyralis_evaluation.learning_meaning_fixture import fixture_output
from tests.support.semantic_loop_scientific_learning import _runtime
from tests.support.semantic_loop_scientific_learning_seed_batch_runtime import (
    _no_candidate,
    _SingleSeedScientificModel,
)


@pytest.mark.parametrize("failure_type", [CodexCliTimeout, CodexCliProtocolError])
@pytest.mark.parametrize("round_number", [1, 2])
@pytest.mark.parametrize("fail_again", [False, True])
def test_timeout_retry_is_bounded_preserved_and_replayed(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
    round_number,
    fail_again,
    failure_type,
):
    class Model(_SingleSeedScientificModel):
        failures = 0

        def __init__(self):
            super().__init__()
            self.seen = []

        def test_learning_hypothesis(self, request):
            self.seen.append(request)
            if bool(request.search_rounds) == (round_number == 2) and self.failures < (
                2 if fail_again else 1
            ):
                self.failures += 1
                raise failure_type("test settled failure")
            if not request.search_rounds:
                return fixture_output(
                    request,
                    decision="search",
                    search_questions=("Find counterexamples.",),
                    reason="Check the historical comparison.",
                )
            return _no_candidate(request)

    model = Model()
    loop, frontier_request, seed_request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    frontier = learning_compat.run_frontier_once(loop, frontier_request)
    request = seed_request.model_copy(update={"seed_id": frontier.seed_ids[0]})
    with pytest.raises(failure_type):
        learning_compat.run_next_seed(loop, request)
    with connection_factory() as c:
        original = c.execute(
            "SELECT row_to_json(a) FROM semantic_runs.attempts a "
            "WHERE semantic_run_id=%s AND status='failed'",
            (request.seed_id,),
        ).fetchone()[0]
    if fail_again:
        with pytest.raises(failure_type):
            learning_compat.run_next_seed(loop, request)
        with pytest.raises(SemanticRunConflict, match="previously failed"):
            learning_compat.run_next_seed(loop, request)
    else:
        outcome = learning_compat.run_next_seed(loop, request)
        assert outcome.provider_calls == 3
        assert outcome.search_count == 1
        count = len(model.seen)
        replay = learning_compat.run_next_seed(loop, request)
        assert replay.replayed and replay.provider_calls == 3
        assert len(model.seen) == count
    with connection_factory() as c:
        retained = c.execute(
            "SELECT row_to_json(a) FROM semantic_runs.attempts a "
            "WHERE semantic_run_id=%s AND attempt_number=%s",
            (request.seed_id, round_number),
        ).fetchone()[0]
        retry = c.execute(
            "SELECT request_digest FROM semantic_runs.attempts "
            "WHERE semantic_run_id=%s AND attempt_number=5",
            (request.seed_id,),
        ).fetchone()
    assert retained == original
    assert retry[0] == original["request_digest"]
    failed_request = model.seen[round_number - 1]
    assert model.seen[round_number] == failed_request


@pytest.mark.parametrize("failure", ["other", "crash", "changed_digest"])
def test_retry_refuses_unsettled_other_or_changed_requests(
    connection_factory, instant, evidence_ledger, object_registry, tenant, failure
):
    class Model(_SingleSeedScientificModel):
        calls = 0

        def test_learning_hypothesis(self, request):
            self.calls += 1
            if failure == "crash":
                raise SystemExit("simulated process death")
            if failure == "other":
                raise RuntimeError("non-timeout failure")
            raise CodexCliTimeout("settled timeout")

    model = Model()
    loop, frontier_request, seed_request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    request = seed_request.model_copy(
        update={"seed_id": learning_compat.run_frontier_once(loop, frontier_request).seed_ids[0]}
    )
    with pytest.raises((RuntimeError, SystemExit, CodexCliTimeout)):
        learning_compat.run_next_seed(loop, request)
    if failure == "changed_digest":
        with connection_factory() as c:
            c.execute(
                "UPDATE semantic_runs.attempts SET request_digest=%s WHERE semantic_run_id=%s",
                ("0" * 64, request.seed_id),
            )
    from fyralis.semantic_loop.scientific_learning import LearningRunIndeterminate

    with pytest.raises((SemanticRunConflict, LearningRunIndeterminate)):
        learning_compat.run_next_seed(loop, request)
    assert model.calls == 1
