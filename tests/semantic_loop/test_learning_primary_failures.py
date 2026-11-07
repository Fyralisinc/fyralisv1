"""Secondary failure persistence never replaces a provider failure or permits replay dispatch."""

import json
from contextlib import contextmanager
from functools import partial
from unittest.mock import patch

import pytest

from fyralis.semantic_loop import learning_compat
from fyralis.semantic_loop.errors import SemanticRunConflict
from fyralis.semantic_loop.learning import LearningRunIndeterminate
from fyralis.semantic_loop.scientific_learning import (
    LearningSeedProposal,
    _LearningHypothesisAttempt,
)
from tests.semantic_loop.test_learning_reference_repair import RepairModel
from tests.support.semantic_loop_learning_reference_repair import restart
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


class ProviderFailure(RuntimeError):
    pass


@pytest.mark.parametrize(
    "path", ["discovery", "single", "batch", "repair_prepare", "repair_log", "repair_mark"]
)
def test_primary_failure_identity_and_durable_inflight_hold_survive_receipt_failure(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
    monkeypatch,
    record_property,
    path,
):
    with connection_factory() as connection:
        database, oid = connection.execute(
            "SELECT current_database(),oid FROM pg_database WHERE datname=current_database()"
        ).fetchone()
    assert database.startswith("fyralis_test_")
    record_property("owned_database", database)
    record_property("owned_database_oid", str(oid))
    primary = ProviderFailure("Original provider failure")
    secondary = SemanticRunConflict("Secondary failure receipt fence")
    calls = []
    model = RepairModel() if path.startswith("repair") else ScientificModel()
    loop, frontier, seed = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )

    def fail(*args, **kwargs):
        calls.append("failed provider")
        if path == "repair_prepare":
            output = model._scientific_output(args[0])
            output = output.model_copy(
                update={
                    "assessment": output.assessment.model_copy(
                        update={"related_entry_version_ids": ("unissued-reference",)}
                    )
                }
            )
            primary.diagnostic_response_bytes = output.model_dump_json().encode()
        raise primary

    def fail_receipt(*args, **kwargs):
        raise secondary

    if path == "discovery":
        monkeypatch.setattr(model, "discover_learning", fail)
        operation = partial(learning_compat.run_frontier_once, loop, frontier)
        failure_marker = "_mark_frontier_failed"
    else:
        sid = learning_compat.run_frontier_once(loop, frontier).seed_ids[0]
        seed = seed.model_copy(update={"seed_id": sid})
        failure_marker = "_fail_hypothesis_attempts"
        if path == "repair_prepare":
            monkeypatch.setattr(model, "test_learning_hypothesis", fail)
            failure_marker = "_prepare_hypothesis_repair"
        elif path.startswith("repair"):
            original = model.test_learning_hypothesis

            def hypothesis(request):
                return fail() if request.repair is not None else original(request)

            monkeypatch.setattr(model, "test_learning_hypothesis", hypothesis)
        elif path == "single":
            monkeypatch.setattr(model, "test_learning_hypothesis", fail)
        else:
            monkeypatch.setattr(model, "test_learning_hypotheses", fail, raising=False)
        operation = partial(learning_compat.run_next_seed, loop, seed)
        if path == "batch":
            row, _ = loop._claim_seed(seed)
            contract = LearningSeedProposal.model_validate_json(json.dumps(row["seed_json"]))
            context = loop.prepare_question(seed, sid, contract)
            attempt = _LearningHypothesisAttempt(seed, sid, 1, context)
            operation = partial(loop._call_hypothesis_model_batch, (attempt,))

    if path == "repair_log":
        connect = loop._connect

        class Connection:
            def __init__(self, value):
                self.value = value

            def __getattr__(self, name):
                return getattr(self.value, name)

            def execute(self, statement, parameters=()):
                if (
                    statement.startswith("UPDATE semantic_runs.attempts SET repair_journal=")
                    and json.loads(parameters[0])["status"] == "failed"
                ):
                    raise secondary
                return self.value.execute(statement, parameters)

        @contextmanager
        def interrupted():
            with connect() as connection:
                yield Connection(connection)

        scope = patch.object(loop, "_connect", interrupted)
    else:
        scope = patch.object(loop, failure_marker, fail_receipt)
    with scope, pytest.raises(ProviderFailure) as caught:
        operation()
    assert caught.value is primary and len(calls) == 1
    assert "failure receipt also failed: SemanticRunConflict" in " ".join(primary.__notes__)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
            "WHERE formation_mode='synthesized'"
        ).fetchone() == (0,)
        if path == "discovery":
            assert connection.execute(
                "SELECT status FROM semantic_runs.learning_batches WHERE learning_run_id=%s",
                (str(frontier.learning_run_id),),
            ).fetchone() == ("model_inflight",)
        else:
            status, journal = connection.execute(
                "SELECT status,repair_journal FROM semantic_runs.attempts WHERE semantic_run_id=%s",
                (sid,),
            ).fetchone()
            assert status == "inflight"
            assert connection.execute(
                "SELECT semantic_calls,status FROM semantic_runs.runs WHERE semantic_run_id=%s",
                (sid,),
            ).fetchone() == (int(path in {"repair_log", "repair_mark"}), "model_inflight")
            if path in {"repair_log", "repair_mark"}:
                assert journal["status"] == ("inflight" if path == "repair_log" else "failed")
    # A fresh runtime observes the actual durable uncertainty and never redispatches this call.
    with pytest.raises(LearningRunIndeterminate):
        fresh = restart(loop)
        learning_compat.run_frontier_once(
            fresh, frontier
        ) if path == "discovery" else learning_compat.run_next_seed(fresh, seed)
    assert len(calls) == 1
