"""Shared identity Goal reads survive source-pipeline recovery without model recall."""

import pytest

from fyralis.app import compose_runtime
from fyralis.semantic_loop import (
    GoalLookupCall,
    PreparedGoalLookupResult,
    reconciliation_request,
)
from scripts.qualify_goal_source_pilot import (
    PILOT_CAPABILITIES,
    pilot_config,
    run_source,
    stage_source,
)
from tests.goals.test_goal_source_pilot import SourceIdentityGoalModel
from tests.support.app_identity_ingestion import NoModel


class LookupAfterIdentity(SourceIdentityGoalModel):
    supports_goal_lookup = True

    def __init__(self):
        super().__init__()
        self.lookup_results = []

    def reconcile_identity_batch(
        self, request, sources, execute_search, apply_batch, lookup_batch, current_turn, **kwargs
    ):
        def apply_and_read(decisions):
            applied = apply_batch(decisions)
            if applied.get("state_ready"):
                turn = reconciliation_request(current_turn())
                owner = next(o.object for o in turn.objects if o.canonical_name == "Rook Systems")
                lookup = kwargs["lookup_goals"]
                prepared = lookup(GoalLookupCall(owner=owner).model_dump(mode="json"))
                assert isinstance(prepared, PreparedGoalLookupResult)
                result = prepared.result
                self.lookup_results.append(result)
                assert result["complete"]
                assert result["goals"] == []
                assert result["publication_sequence"] == 0
                assert "remaining_lookups" not in result
                refreshed = current_turn()
                assert prepared.turn == refreshed
                assert refreshed.goal_lookup_results == (result,)
                assert not refreshed.goals
            return applied

        return super().reconcile_identity_batch(
            request, sources, execute_search, apply_and_read, lookup_batch, current_turn, **kwargs
        )


@pytest.mark.parametrize("crash_after_state", (False, True))
def test_shared_lookup_receipt_is_frozen_and_recovered(connection_factory, crash_after_state):
    model = LookupAfterIdentity()
    app = compose_runtime(
        connection_factory,
        model,
        identity_model=NoModel(),
        semantic_config=pilot_config(),
        normal_write_capabilities=PILOT_CAPABILITIES,
    )
    viewer, source_ids, _, _ = stage_source(app)
    failures = []

    def fault(point):
        if crash_after_state and point == "after_state_commit" and not failures:
            failures.append(point)
            raise RuntimeError("injected post-lookup source interruption")

    if crash_after_state:
        with pytest.raises(RuntimeError, match="post-lookup source interruption"):
            run_source(app, connection_factory, model, viewer, source_ids, fault=fault)
    result = run_source(app, connection_factory, model, viewer, source_ids, fault=fault)
    assert result.acknowledged
    assert result.batch.terminal_outcome.goal_receipt is not None
    assert model.shared_calls == 1
    assert len(model.lookup_results) == 1
    with connection_factory() as connection:
        rows = connection.execute(
            "SELECT goal_lookups FROM semantic_runs.runs WHERE jsonb_array_length(goal_lookups)>0"
        ).fetchall()
    assert len(rows) == 1
    receipts = rows[0][0]
    assert len(receipts) == 1
    assert receipts[0]["snapshot"]["publication_sequence"] == 0
    assert receipts[0]["snapshot"]["goals"] == []
    assert receipts[0]["complete"]
    assert run_source(app, connection_factory, model, viewer, source_ids).replayed
    assert model.shared_calls == 1
    assert len(model.lookup_results) == 1
